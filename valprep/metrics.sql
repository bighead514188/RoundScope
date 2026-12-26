-- Retrospective features only. Never join outcomes into a cutoff snapshot.
CREATE TABLE player_rounds AS
WITH combat AS (
    SELECT series_id, session_no, game_id, round_no, actor_id, target_id, kind,
           enemy_damage, assist_ids, event_id, elapsed_ms,
           row_number() OVER (
               PARTITION BY series_id, session_no, game_id, round_no,
                            CASE WHEN kind = 'team-completed-plantBomb' THEN 'player-completed-plantBomb'
                                 ELSE kind END
               ORDER BY seq, event_index
           ) AS ordinal
    FROM live_events
    WHERE kind IN ('player-killed-player','player-teamkilled-player','player-selfkilled-player',
                   'player-completed-plantBomb','team-completed-plantBomb',
                   'player-completed-defuseBomb','player-damaged-player')
), stats AS (
    SELECT p.series_id, p.session_no, p.game_id, p.round_no, p.player_id,
           count(*) FILTER (kind = 'player-killed-player' AND actor_id = player_id) AS kills,
           count(*) FILTER (kind IN ('player-killed-player','player-teamkilled-player','player-selfkilled-player')
                            AND target_id = player_id) AS deaths,
           CASE WHEN count(*) FILTER (kind = 'player-killed-player' AND assist_ids IS NULL) = 0
                THEN count(*) FILTER (list_contains(assist_ids, player_id)) END AS assists,
           CASE WHEN count(*) FILTER (kind = 'player-damaged-player' AND actor_id = player_id
                                       AND enemy_damage IS NULL) = 0
                THEN coalesce(sum(enemy_damage) FILTER (actor_id = player_id), 0)::BIGINT END AS damages,
           max(actor_id = player_id) FILTER (kind = 'player-killed-player' AND ordinal = 1) AS first_kill,
           max(target_id = player_id) FILTER (kind = 'player-killed-player' AND ordinal = 1) AS first_death,
           max(event_id) FILTER (kind = 'player-killed-player' AND ordinal = 1) AS first_kill_event_id,
           max(elapsed_ms) FILTER (kind = 'player-killed-player' AND ordinal = 1) AS first_kill_ms,
           count(*) FILTER (kind = 'player-completed-plantBomb' AND ordinal = 1 AND actor_id = player_id) > 0 AS planted,
           max(actor_id) FILTER (kind = 'team-completed-plantBomb' AND ordinal = 1) AS plant_team_id,
           max(event_id) FILTER (kind IN ('player-completed-plantBomb','team-completed-plantBomb')
                                  AND ordinal = 1) AS plant_event_id,
           max(elapsed_ms) FILTER (kind IN ('player-completed-plantBomb','team-completed-plantBomb')
                                    AND ordinal = 1) AS plant_ms,
           count(*) FILTER (kind = 'player-completed-defuseBomb' AND actor_id = player_id) > 0 AS defused
    FROM round_players p LEFT JOIN combat USING (series_id, session_no, game_id, round_no)
    GROUP BY ALL
)
SELECT p.*, s.* EXCLUDE (series_id, session_no, game_id, round_no, player_id)
FROM round_players p JOIN stats s USING (series_id, session_no, game_id, round_no, player_id);

CREATE TABLE team_rounds AS
WITH totals AS (
    SELECT series_id, session_no, game_id, round_no, team_id, team_name, side,
           string_agg(agent, '+' ORDER BY agent) AS composition,
           CASE WHEN count(start_loadout) = 5 THEN sum(start_loadout)::INTEGER END AS loadout,
           CASE WHEN count(start_money) = 5 THEN sum(start_money)::INTEGER END AS money,
           CASE WHEN count(start_operator) = 5 THEN sum(start_operator)::INTEGER END AS operators,
           sum(kills)::INTEGER AS kills, sum(deaths)::INTEGER AS deaths,
           CASE WHEN count(assists) = 5 THEN sum(assists)::INTEGER END AS assists,
           CASE WHEN count(damages) = 5 THEN sum(damages)::BIGINT END AS damages,
           bool_or(first_kill) AS first_kill, max(first_kill_ms) AS first_kill_ms,
           max(first_kill_event_id) AS first_kill_event_id,
           bool_or(planted OR coalesce(plant_team_id = team_id, false)) AS planted,
           max(plant_ms) AS plant_ms, max(plant_event_id) AS plant_event_id, bool_or(defused) AS defused
    FROM player_rounds
    GROUP BY ALL
), teams AS (
    SELECT t.*, map_name, patch, live_start, duration_ms, team_id = winner_team_id AS won,
           count(*) FILTER (team_id = winner_team_id) OVER (
               PARTITION BY series_id, session_no, game_id, team_id ORDER BY round_no
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) AS score_before,
           CASE WHEN round_no IN (1, 13) THEN 'pistol'
                WHEN loadout IS NULL THEN 'unknown'
                WHEN loadout < 7500 THEN 'eco'
                WHEN loadout < 15000 THEN 'light'
                WHEN loadout < 19000 THEN 'mixed'
                ELSE 'full' END AS buy
    FROM totals t JOIN rounds USING (series_id, session_no, game_id, round_no)
)
SELECT t.*, o.team_id AS opponent_id, o.team_name AS opponent_name,
       o.score_before AS opp_score_before, o.composition AS opp_composition,
       o.loadout AS opp_loadout, o.money AS opp_money, o.buy AS opp_buy, o.operators AS opp_operators
FROM teams t JOIN teams o USING (series_id, session_no, game_id, round_no)
WHERE t.team_id <> o.team_id;
