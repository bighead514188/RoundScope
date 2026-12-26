CREATE TABLE settings (step_ms INTEGER, max_age_ms INTEGER);

CREATE TABLE sessions (
    series_id VARCHAR, session_no INTEGER, grid_valid BOOLEAN,
    envelopes INTEGER, events INTEGER, clock_regressions INTEGER,
    excluded_reason VARCHAR, PRIMARY KEY (series_id, session_no)
);
CREATE TABLE sources (
    series_id VARCHAR PRIMARY KEY, supplement_present BOOLEAN,
    supplemental_casts INTEGER, outside_grid INTEGER, unused_links INTEGER
);
CREATE TABLE rounds (
    series_id VARCHAR, session_no INTEGER, game_id VARCHAR, round_no INTEGER,
    map_name VARCHAR, patch VARCHAR, live_start TIMESTAMPTZ, duration_ms INTEGER, end_exclusive_ms INTEGER,
    winner_team_id VARCHAR, PRIMARY KEY (series_id, session_no, game_id, round_no)
);
CREATE TABLE round_players (
    series_id VARCHAR, session_no INTEGER, game_id VARCHAR, round_no INTEGER,
    team_id VARCHAR, team_name VARCHAR, side VARCHAR, player_id VARCHAR,
    player_name VARCHAR, agent VARCHAR, start_money INTEGER, start_loadout INTEGER,
    start_operator BOOLEAN, start_armor INTEGER, start_inventory VARCHAR[],
    primary_weapon VARCHAR, sidearm VARCHAR,
    PRIMARY KEY (series_id, session_no, game_id, round_no, player_id)
);
CREATE TABLE round_events (
    series_id VARCHAR, session_no INTEGER, game_id VARCHAR, round_no INTEGER,
    event_id VARCHAR, seq INTEGER, event_index INTEGER, kind VARCHAR, phase VARCHAR,
    occurred_at TIMESTAMPTZ, elapsed_ms INTEGER, available_ms INTEGER,
    actor_id VARCHAR, target_id VARCHAR, cast_quality VARCHAR,
    cast_x_cm DOUBLE, cast_y_cm DOUBLE, cast_z_cm DOUBLE, frame_after_ms INTEGER,
    enemy_damage INTEGER, assist_ids VARCHAR[],
    PRIMARY KEY (series_id, session_no, event_id)
);
CREATE TABLE player_updates (
    series_id VARCHAR, session_no INTEGER, game_id VARCHAR, round_no INTEGER,
    player_id VARCHAR, available_ms INTEGER, event_id VARCHAR, alive BOOLEAN,
    reported_health INTEGER, max_health INTEGER, reported_armor INTEGER, x_cm DOUBLE, y_cm DOUBLE,
    position_ms INTEGER, position_event_id VARCHAR,
    PRIMARY KEY (series_id, session_no, game_id, round_no, player_id, available_ms)
);
