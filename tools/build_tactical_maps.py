"""Compile tactical geometry into offline, normalized SVG layers.

Build dependency only: numpy and shapely >= 2.0. Derived from Icarus
(SunkenInTime/icarus, Apache-2.0, see web/icarus.html). No changes to
the projection used by the analysis service or to match observations.
"""
import gzip
import json
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

import numpy as np
from shapely import Polygon, get_parts, union_all

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build/geo"
DEST = ROOT / "web/art/tactical"
REV = "9dc88d39723ed49a90118ec0c3a949097b20ae18"
BASE = f"https://raw.githubusercontent.com/SunkenInTime/icarus/{REV}/"


def source(name):
    path = CACHE / Path(name).name
    if not path.is_file():
        tmp = path.with_suffix(".download")
        subprocess.run(["curl", "-fsSL", "--max-time", "120", "--retry", "2",
                        BASE+name, "-o", str(tmp)], check=True)
        tmp.replace(path)
    return path


def registration():
    # Geometry is in attack-side SVG units. Invert native metres -> SVG
    # (x/100, -y/100), then project world cm using scout.spatial.project.
    data = source("lib/replay/replay_map_projection.dart").read_text(encoding="utf8")
    return {key: np.array([float(x) for x in values.split(",")]+[0, 0, 1]).reshape(3, 3)
            for key, values in re.findall(r"MapValue\.(\w+): _Affine\(([^)]+)\)", data)}


def geometry(obj):
    result = Polygon()
    for ring in obj["rings"]:
        if len(ring) >= 6:
            shape = Polygon(np.array(ring).reshape(-1, 2)).buffer(0)
            result = result.symmetric_difference(shape)
    return result


def outline(geom, min_area=0.6):
    paths = []
    for piece in get_parts(geom.simplify(.22)):
        if piece.area < min_area:
            continue
        for ring in [piece.exterior, *piece.interiors]:
            paths.append("M"+" ".join(f"{x:.2f},{y:.2f}" for x, y in ring.coords[:-1])+"Z")
    return "".join(paths)


def usable(obj):
    # Whitelist geometry only. Do not embed external CSS, links, text or scripts.
    tag = obj.tag.split("}")[-1]
    if tag not in ("path", "circle", "ellipse", "rect", "polygon", "line"):
        return ""
    allowed = ["x","y","x1","x2","y1","y2","width","height","r","rx","ry",
               "cx","cy","d","points","transform","fill-rule"]
    attrs = " ".join(f'{k}="{v}"' for k, v in obj.attrib.items()
                     if k in allowed and re.fullmatch(r"[\w ,.\-+()]+", v))
    return f"<{tag} {attrs}/>"


def compile_map(name, transform, native):
    a, b, c, d = transform
    target = np.array([[0, -a*100, c], [b*100, 0, d], [0, 0, 1]])
    matrix = target @ np.linalg.inv(native)
    matrix[:2] *= 1000
    scale = np.linalg.norm(matrix[0, :2])
    m = " ".join(f"{v:.8f}" for v in matrix[:2].T.flat)
    model = json.loads(gzip.decompress(source(f"assets/maps/{name}_svg_height_attack.json.gz").read_bytes()))
    assert model["map"] == name and model["side"] == "attack"
    floor = union_all([geometry(o) for o in model["receiver"]])
    walls = union_all([geometry(o) for o in model["walls"] if o["bands"] == [[0.0, None]]])
    low = union_all([geometry(o) for o in model["walls"]
                     if o["bands"][0][0] == 0 and o["bands"][0][1] is not None])
    supports = [o for o in model["supports"] if o["label"] not in ("Ground", "Platform")]
    cover = union_all([geometry(o) for o in supports]).buffer(.08).buffer(-.08)
    outline_floor = outline(floor)
    assert floor.area > 10000 and supports and outline_floor
    # Fill enclosed solid structures. Leave the exterior of the level transparent.
    mass = union_all([Polygon(p.exterior) for p in get_parts(floor) if p.area>40])
    platforms = [(o["surfaceElevationMeters"], geometry(o))
                 for o in model["supports"] if o["label"] == "Platform"]
    levels = [(z, p) for z, p in platforms if p.area > 4 and np.isfinite(z)]
    layers = []
    if levels:
        midpoint = np.median([z for z, _ in levels])
        for delta, color in [(-1, "#243441"), (1, "#52697b"), (3, "#6b8190")]:
            pieces = [p for z, p in levels if (z-midpoint)*np.sign(delta) >= abs(delta)*.8]
            band = union_all(pieces).buffer(.35).buffer(-.35).intersection(floor)
            layers.append(f'<path d="{outline(band, 4)}" fill="{color}" opacity=".62"/>')

    def shapes(key):
        art = ET.parse(source(f"assets/maps/{name}_{key}.svg")).getroot()
        _, _, width, height = map(float, art.attrib["viewBox"].split())
        sx, sy = model["viewBox"][2]/width, model["viewBox"][3]/height
        assert .94 < sx < 1.06 and .94 < sy < 1.06
        for obj in art.iter():
            if shape := usable(obj):
                yield obj, f'<g transform="scale({sx:.6f} {sy:.6f})">{shape}</g>'

    sites, edges, lines, portals = [], [], [], []
    for o, shape in shapes("map"):
        if o.get("fill") == "#F08234":
            sites.append(shape)
        elif o.get("stroke") == "#B27C40":
            edges.append(shape)
        elif o.get("fill") == "#B27C40":
            lines.append(shape)
        elif name == "bind" and o.get("fill") == "white" and o.tag.endswith("path"):
            if o.get("fill-opacity"):
                portals.append(f'<g opacity=".45">{shape}</g>')
            else:
                portals.append(shape)
    assert sites
    header = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" width="2000" height="2000">
<!-- Modified for RoundScope: registered coordinates and custom geometry layers.
Icarus / Copyright 2026 Dara Adedeji / Apache-2.0 / see /icarus.html -->
<g transform="matrix({m})" fill-rule="evenodd" stroke-linejoin="round" stroke-linecap="round">"""
    svg = header+f"""
<defs>
 <pattern id="hatch" width="3.5" height="3.5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
  <rect width="3.5" height="3.5" fill="#526779"/><path d="M0 0V3.5" stroke="#8399a9" stroke-width="1.6"/>
 </pattern>
 <path id="floor" d="{outline_floor}"/>
 <pattern id="solid" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
  <rect width="5" height="5" fill="#152230"/><path d="M0 0V5" stroke="#1e3040" stroke-width="1.8"/>
 </pattern>
</defs>
<path d="{outline(mass)}" fill="url(#solid)" stroke="#172938" stroke-width="7"/>
<use href="#floor" transform="translate(0 1.8)" stroke="#09151f" stroke-width="3.8"/>
<use href="#floor" fill="#344958" stroke="#698296" stroke-width="2.4"/>
{''.join(layers)}
<use href="#floor" fill="none" stroke="#b0c6d4" stroke-width=".94"/>
<g fill="#b5984c" fill-opacity=".46" stroke="#dfbc68" stroke-width=".75">{''.join(sites)}</g>
<path d="{outline(low)}" fill="url(#hatch)" stroke="#9cb1be" stroke-width=".65"/>
<path d="{outline(walls)}" fill="#14232e" stroke="#95aebe" stroke-width=".7"/>
<g fill="none" stroke="#bbcfda" stroke-width=".65">{''.join(edges)}</g>
<g fill="#b0c6d4" opacity=".82">{''.join(lines)}</g>
<g fill="#c3afff">{''.join(portals[:-2])}</g>
<path d="{outline(cover)}" fill="#76939f" stroke="#101d27" stroke-width="2.3"/>
<path d="{outline(cover)}" fill="url(#hatch)" stroke="#f1f9ff" stroke-width="1.1"/>
</g></svg>
"""
    (DEST/f"{name}.svg").write_text(svg, encoding="utf8")
    extra = [header]
    for o, shape in shapes("spawn_walls"):
        color = "#64f4c8" if o.get("fill") == "#57FBA9" else "#ff7684"
        extra.append(f'<g fill="{color}" opacity=".79">{shape}</g>')
    for o, shape in shapes("ult_orbs"):
        if o.get("fill") not in ("white", "#FFFFFF"):
            extra.append(f'<g fill="#172633" stroke="#e5e7ff" stroke-width="1.5">{shape}</g>')
    (DEST/f"{name}-start.svg").write_text("\n".join(extra+["</g></svg>"]), encoding="utf8")
    print(name, len(svg), len(supports), round(scale, 3), flush=True)


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True, parents=True)
    DEST.mkdir(exist_ok=True, parents=True)
    maps = json.loads((ROOT/"scout/maps.json").read_bytes())
    matrices = registration()
    for name, meta in maps.items():
        compile_map(name, meta["transform"], matrices[name])
