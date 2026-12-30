"""Use opposite sides and independent historical samples for match preparation."""

from .spatial import MAPS

OPPOSITE = {"attacker": "defender", "defender": "attacker"}


def select_match(scout, params, extra=()):
    required = {"team", "opponent", "map", "side"}
    if not required <= params.keys() <= required | {"patch"} | set(extra) or any(
            not isinstance(v, str) or len(v) > 180 or v != v.strip() or not v.isprintable()
            for v in params.values()):
        raise ValueError("Invalid preparation filters")
    team, opponent = params["team"], params["opponent"]
    area, side, patch = params["map"], params["side"], params.get("patch", "")
    if team not in scout.by_team or opponent not in scout.by_team or team == opponent:
        raise ValueError("Choose two different teams")
    if side not in OPPOSITE or not area or (area not in MAPS and area not in scout.info["maps"]):
        raise ValueError("Invalid map or side")

    def selected(tid, role):
        return [r for r in scout.by_team[tid] if r["map_name"] == area and r["side"] == role
                and (not patch or r["patch"] == patch)]

    enemy = OPPOSITE[side]
    return selected(team, side), selected(opponent, enemy), enemy
