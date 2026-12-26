"""Cache game map/agent artwork and callout metadata for the local scouting UI."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "web" / "art"


def download(url, target):
    if target.is_file() and target.stat().st_size:
        return
    if not re.match(r"^https://(media\.)?valorant-api\.com/", url):
        raise ValueError(url)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".download")
    subprocess.run(["curl", "-fsSL", "--max-time", "150", "--retry", "2",
                    "--compressed", url, "-o", str(temp)], check=True)
    if target.suffix == ".png" and not temp.read_bytes().startswith(b"\x89PNG"):
        raise ValueError(url)
    temp.replace(target)
    print("cached", target.name)


def catalog(kind, query):
    path = ROOT / "build" / f"{kind}.json"
    download(f"https://valorant-api.com/v1/{kind}?{query}", path)
    return json.loads(path.read_bytes())["data"]


if __name__ == "__main__":
    tasks = []
    maps = {}
    for m in sorted(catalog("maps","language=en-US"), key=lambda d: d["displayName"] != "Lotus"):
        if not m["xMultiplier"] or not m["callouts"]:
            continue
        key = m["displayName"].lower()
        if not key.isalpha():
            raise ValueError(key)
        tasks.append((m["displayIcon"], ART / "maps" / f"{key}.png"))
        tasks.append((m["listViewIcon"], ART / "banners" / f"{key}.png"))
        maps[key] = {
            "transform": [m[k] for k in ("xMultiplier","yMultiplier","xScalarToAdd","yScalarToAdd")],
            "regions": [[c["superRegionName"], c["regionName"],
                         round(c["location"]["x"], 2), round(c["location"]["y"], 2)]
                        for c in m["callouts"]]
        }
    folder = ROOT / "scout"
    folder.mkdir(exist_ok=True)
    (folder / "maps.json").write_text(json.dumps(maps, ensure_ascii=False), encoding="utf8")
    for a in catalog("agents", "isPlayableCharacter=true"):
        key = re.sub("[^a-z]", "", a["displayName"].lower())
        tasks.append((a["displayIcon"], ART / "agents" / f"{key}.png"))
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(lambda args: download(*args), tasks))
