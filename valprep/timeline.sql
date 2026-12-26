-- All coordinates below belong to the player, never an ability's destination.
CREATE VIEW casts AS
SELECT e.series_id, e.session_no, e.game_id, e.round_no, r.map_name, r.patch,
       p.team_id, p.team_name, p.side, e.actor_id AS player_id, p.player_name, p.agent,
       e.event_id, e.target_id AS ability, e.phase, e.elapsed_ms, e.available_ms,
       e.cast_quality, e.cast_x_cm, e.cast_y_cm, e.cast_z_cm, e.frame_after_ms,
       CASE WHEN e.cast_quality = 'ok'
            THEN greatest(e.available_ms, e.elapsed_ms + e.frame_after_ms)
       END AS cast_position_available_ms
FROM round_events e JOIN rounds r USING (series_id, session_no, game_id, round_no)
LEFT JOIN round_players p
  ON (e.series_id, e.session_no, e.game_id, e.round_no, e.actor_id)
   = (p.series_id, p.session_no, p.game_id, p.round_no, p.player_id)
WHERE e.kind = 'player-used-ability';

-- Cutoffs are measured from freeze end. A live event can tie the
-- result timestamp but precede it in the feed. Keep the terminal millisecond.
CREATE VIEW time_slices AS
SELECT series_id, session_no, game_id, round_no, map_name, patch,
       tick AS start_ms, least(tick + step_ms, end_exclusive_ms) AS end_ms
FROM rounds CROSS JOIN settings,
     LATERAL range(0, end_exclusive_ms, step_ms) AS clock(tick);

-- Event windows are retrospective. Keep them separate from state at the cutoff.
CREATE VIEW live_events AS
SELECT e.*, (elapsed_ms // step_ms) * step_ms AS start_ms
FROM round_events e JOIN rounds USING (series_id, session_no, game_id, round_no)
CROSS JOIN settings
WHERE phase = 'live' AND elapsed_ms >= 0 AND elapsed_ms < end_exclusive_ms;

-- A state is usable only once the stream has reached its sequence watermark.
-- The age of an unchanged coordinate is deliberately conservative.
CREATE TABLE player_slices AS
WITH ticks AS (
    SELECT s.* EXCLUDE (end_ms), p.team_id, p.side, p.player_id, p.agent, max_age_ms
    FROM time_slices s JOIN round_players p USING (series_id, session_no, game_id, round_no)
    CROSS JOIN settings
), aligned AS (
    SELECT t.*, u.event_id AS state_event_id, u.available_ms AS state_available_ms,
           u.alive, u.reported_armor,
           CASE WHEN (u.alive AND u.reported_health BETWEEN 1 AND u.max_health)
                       OR (NOT u.alive AND u.reported_health = 0)
                THEN u.reported_health END AS health,
           u.position_event_id, u.x_cm, u.y_cm,
           t.start_ms - u.position_ms AS position_age_ms
    FROM ticks t ASOF LEFT JOIN player_updates u
      ON t.series_id = u.series_id AND t.session_no = u.session_no
     AND t.game_id = u.game_id AND t.round_no = u.round_no
     AND t.player_id = u.player_id AND t.start_ms >= u.available_ms
), classified AS (
    SELECT *, CASE
        WHEN NOT alive THEN 'dead'
        WHEN alive IS NULL OR position_age_ms IS NULL THEN 'unknown'
        WHEN position_age_ms > max_age_ms THEN 'stale'
        WHEN position_age_ms = 0 THEN 'at_cutoff'
        ELSE 'carried'
    END AS position_status
    FROM aligned
)
SELECT * EXCLUDE (x_cm, y_cm, max_age_ms),
       CASE WHEN position_status IN ('at_cutoff', 'carried') THEN x_cm END AS x_cm,
       CASE WHEN position_status IN ('at_cutoff', 'carried') THEN y_cm END AS y_cm
FROM classified;

CREATE VIEW team_slices AS
SELECT series_id, session_no, game_id, round_no, start_ms, team_id, side,
       count(*) FILTER (alive) AS alive_count,
       count(*) FILTER (alive IS NULL) AS unknown_life_count,
       count(x_cm) AS positioned_count,
       count(x_cm) / nullif(count(*) FILTER (alive), 0) AS position_coverage
FROM player_slices
GROUP BY ALL;

-- Descriptive only. Compare equal windows over the same eligible player-rounds.
-- A repeated cast in a window contributes one hit, even when its location is missing.
CREATE MACRO opening_windows(agent_code, ability_code, width_ms, n_windows) AS TABLE (
    WITH eligible AS (
        SELECT p.series_id, p.session_no, p.game_id, p.round_no, r.map_name, r.patch,
               p.team_id, p.team_name, p.player_id, p.player_name, p.agent, p.side,
               idx * width_ms AS from_ms, (idx + 1) * width_ms AS until_ms
        FROM round_players p JOIN rounds r USING (series_id, session_no, game_id, round_no)
        CROSS JOIN range(n_windows) win(idx)
        WHERE p.agent = agent_code AND r.duration_ms >= width_ms * n_windows
    )
    SELECT w.*, ability_code AS ability, count(c.event_id) AS cast_count,
           count(c.cast_x_cm) AS located_casts, count(c.event_id) > 0 AS hit,
           list(c.event_id ORDER BY c.elapsed_ms, c.event_id)
                FILTER (c.event_id IS NOT NULL) AS event_ids
    FROM eligible w LEFT JOIN casts c
      ON (w.series_id, w.session_no, w.game_id, w.round_no, w.player_id)
       = (c.series_id, c.session_no, c.game_id, c.round_no, c.player_id)
     AND c.phase = 'live' AND c.ability = ability_code
     AND c.elapsed_ms >= w.from_ms AND c.elapsed_ms < w.until_ms
    GROUP BY ALL
);
