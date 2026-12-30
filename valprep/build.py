"""Build an independent, reproducible local snapshot of the selected series."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import orjson

from .grid import parse_series

PACKAGE = Path(__file__).resolve().parent


def insert_batch(db, tables):
    # Bound serialization memory independently of the number of series.
    for table, rows in tables.items():
        relation = db.table(table)
        fields = dict(zip(relation.columns, map(str, relation.types)))
        schema = orjson.dumps([fields]).decode()
        empty = dict.fromkeys(fields)
        for i in range(0, len(rows), 5000):
            batch = orjson.dumps([empty | row for row in rows[i:i + 5000]]).decode()
            db.execute(f"INSERT INTO {table} SELECT unnest(from_json_strict(?, ?), recursive := true)",
                       [batch, schema])


def check_scores(db, path: Path):
    """Reconcile each accepted map and team with the independently published score index."""
    expected = {}
    accepted = set(db.execute(
        "SELECT series_id, session_no FROM sessions WHERE excluded_reason IS NULL"
    ).fetchall())
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["series_id"], int(row["session"]))
            if row["title"] != "val" or key not in accepted:
                continue
            if row["session_valid"].lower() != "true" or row["finished"].lower() != "true":
                raise ValueError(f"Inconsistent map status in index for {key}")
            for team in ("team1", "team2"):
                team_key = (*key, row["game_id"], row[f"{team}_id"])
                if team_key in expected:
                    raise ValueError(f"Duplicate score in index for {team_key}")
                expected[team_key] = int(row[f"{team}_score"])
    actual = db.execute("""
        WITH teams AS (
            SELECT DISTINCT series_id, session_no, game_id, round_no, team_id FROM round_players
        )
        SELECT series_id, session_no, game_id, team_id, count(*) FILTER (team_id = winner_team_id)
        FROM teams JOIN rounds USING (series_id, session_no, game_id, round_no)
        GROUP BY ALL
    """).fetchall()
    scores = {tuple(row[:4]): row[4] for row in actual}
    if scores != expected:
        wrong = next(key for key in scores.keys() | expected.keys() if scores.get(key) != expected.get(key))
        raise ValueError(f"Score mismatch for {wrong}: feed={scores.get(wrong)}, index={expected.get(wrong)}")


def validate(db):
    """Fail closed on ambiguous grain, future observations or leaked coordinates."""
    checks = {
        "incorrect team plant attribution": """
            WITH events AS (
                SELECT DISTINCT series_id, session_no, game_id, round_no, 1 AS recorded
                FROM live_events WHERE kind IN ('player-completed-plantBomb','team-completed-plantBomb')
            )
            SELECT 1 FROM team_rounds LEFT JOIN events USING(series_id, session_no, game_id, round_no)
            GROUP BY series_id, session_no, game_id, round_no, recorded
            HAVING count(*) <> 2 OR sum(planted) <> coalesce(recorded, 0)
                OR count(plant_ms) <> 2 * coalesce(recorded, 0)
                OR count_if(planted AND side <> 'attacker') > 0""",
        "duplicate player tick": """
            SELECT 1 FROM player_slices
            GROUP BY series_id, session_no, game_id, round_no, start_ms, player_id
            HAVING count(*) <> 1""",
        "incomplete tick": """
            SELECT 1 FROM time_slices LEFT JOIN player_slices
            USING (series_id, session_no, game_id, round_no, start_ms)
            GROUP BY series_id, session_no, game_id, round_no, start_ms
            HAVING count(player_id) <> 10 OR count(DISTINCT team_id) <> 2""",
        "invalid state": """
            SELECT 1 FROM player_slices
            WHERE state_available_ms > start_ms OR position_age_ms < 0
               OR (x_cm IS NULL) <> (y_cm IS NULL)
               OR (position_status IN ('unknown','dead','stale') AND x_cm IS NOT NULL)""",
        "invalid cast": """
            SELECT 1 FROM casts WHERE team_id IS NULL
               OR (cast_quality = 'ok') <> (cast_x_cm IS NOT NULL AND cast_y_cm IS NOT NULL)
               OR (cast_quality = 'ok' AND (frame_after_ms IS NULL OR frame_after_ms < 0))""",
        "unassigned live event": """
            SELECT 1 FROM round_events e LEFT JOIN
              (live_events JOIN time_slices USING (series_id, session_no, game_id, round_no, start_ms)) b
            ON e.series_id=b.series_id AND e.session_no=b.session_no AND e.event_id=b.event_id
            WHERE e.phase='live' AND b.event_id IS NULL""",
    }
    for problem, query in checks.items():
        if db.execute(query + " LIMIT 1").fetchone():
            raise ValueError(problem)


def build(root: Path, series_ids, output: Path, step_ms=1000, max_age_ms=2000, *, progress=None):
    if step_ms <= 0 or max_age_ms < 0:
        raise ValueError("step_ms must be positive and max_age_ms non-negative")
    if output.suffix != ".duckdb":
        raise ValueError("Output must be a .duckdb file")
    ids = list(dict.fromkeys(series_ids))
    if not ids:
        raise ValueError("Select at least one series")
    output.parent.mkdir(parents=True, exist_ok=True)
    # A failed parse or check must not invalidate a previously usable snapshot.
    with TemporaryDirectory(dir=output.parent) as folder:
        temp = Path(folder) / "scouting.duckdb"
        with duckdb.connect(str(temp)) as db:
            db.execute("SET TimeZone = 'UTC'")
            db.execute((PACKAGE / "schema.sql").read_text(encoding="utf-8"))
            db.execute("INSERT INTO settings VALUES (?, ?)", [step_ms, max_age_ms])
            for index, sid in enumerate(ids, 1):
                for tables in parse_series(root, sid):
                    insert_batch(db, tables)
                if progress:
                    progress(index, len(ids))
            check_scores(db, root / "meta" / "games.csv")
            db.execute((PACKAGE / "timeline.sql").read_text(encoding="utf-8"))
            db.execute((PACKAGE / "metrics.sql").read_text(encoding="utf-8"))
            validate(db)
            report = db.execute("""
                SELECT count(DISTINCT series_id), count(DISTINCT game_id), count(*),
                       (SELECT count(*) FROM player_slices),
                       (SELECT count(*) FROM casts), (SELECT count(cast_x_cm) FROM casts)
                FROM rounds
            """).fetchone()
            excluded = db.execute("""
                SELECT series_id, session_no, excluded_reason FROM sessions
                WHERE excluded_reason IS NOT NULL ORDER BY 1,2
            """).fetchall()
        if not report[2] and output.exists():
            raise ValueError(f"No valid rounds, preserving previous snapshot. Exclusions: {excluded}")
        temp.replace(output)
    return report, excluded
