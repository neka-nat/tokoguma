"""Build the robot viewer and left-front bench from a staged public catalog."""

import hashlib
import json
from pathlib import Path

from tools.catalog import CAD, SCHEMA, keyed, require, rows

from .bindings import resolver
from .library import library
from .model import encode, geometry

SOURCE = Path("tools/navi")
ROBOT = ("app.js", "details.js", "wiring.js", "library.js", "sheet.js", "controller.js")
BENCH = ("fl_store.js", "fl_ui.js", "fl_records.js", "fl_view.js", "fl_navigation.js", "fl_logic.js")
DOWNLOADS = {".3mf", ".csv", ".dxf", ".glb", ".json", ".step", ".stl"}


def inline(data):
    """A JSON script element must never contain an HTML end tag."""
    return (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def script(root, name):
    text = (root / SOURCE / name).read_text(encoding="utf-8")
    require("</script" not in text.lower(), name)
    return text


def render(root, template, css, scripts, data, mesh, files):
    page = (root / SOURCE / template).read_text(encoding="utf-8")
    values = {
        "STYLE": script(root, css),
        "GEOMETRY": encode(mesh),
        "DATA": inline(data),
        "RENDERER": script(root, "renderer.js"),
        "FILES": files,
        "APP": "\n".join(script(root, s) for s in scripts),
    }
    for key, value in values.items():
        marker = f"/* {key} */"
        require(page.count(marker) == 1, f"{template}: {key}")
        page = page.replace(marker, value)
    return page.encode("utf-8")


def robot(root, data, hashes):
    """Derive captions and 3D buffers without changing catalog quantities or IDs."""
    require(data["schema"] == SCHEMA and data["hardware"] == "UNTESTED", "catalog")
    require(data["placementsSha256"] == hashes[CAD / "bom/placements.json"], "placements")
    require(data["modelSha256"] == hashes[Path(data["model"])], "robot GLB")
    occurrence = keyed(data["occurrences"])
    parts = {}
    for part in data["parts"]:
        item = part.copy()
        item["urls"] = [[link[k] for k in ("kind", "label", "url", "note")] for link in item.pop("links")]
        if item["kind"] == "component":
            item["qty"] = item["groupQty"]
        parts[item["id"]] = item

    guides = {
        g["id"]: {
            "title": g["title"],
            "points": g["points"],
            "number": g["number"],
            "pdf": g["pdf"],
            "focusByLeg": g.get("focusByLeg", {}),
            "check": g["inspectionIds"][0],
            "image": g["diagram"],
            "defaultFocusId": g["defaultFocusId"],
        }
        for g in data["steps"]
    }
    checks = keyed(rows(root / data["inspections"]), "番号")
    used = {v["check"] for v in [*parts.values(), *guides.values()] if v.get("check")}
    require(used <= checks.keys(), "inspection IDs")
    objects, mesh, stats, _ = geometry((root / data["model"]).read_bytes(), resolver(data))
    require(occurrence.keys() == keyed(objects).keys(), "missing selection")
    require(stats["leaves"] == sum(len(o["geometry"]) for o in occurrence.values()), "missing shapes")
    aliases = {}
    for obj in objects:
        row = occurrence[obj["id"]]
        for field in ("quantities", "stepIds", "pairedWith", "leg"):
            if field in row:
                obj[field] = row[field]
        # Legacy frame links used CAD member names for these two split groups.
        if row["id"].startswith(("frame/deck_fix_", "frame/clamp_")):
            source = "/".join(row["geometry"][0]["path"].split("/")[:2])
            if "/clamp_" in row["id"]:
                source += "/" + row["id"].split("/")[-1]
            aliases[source] = row["id"]
    for name in data["revisions"]:
        path = CAD / name / f"{name}-assembly.html"
        require('id="jump3d"' in (root / path).read_text(encoding="utf-8"), f"regenerate {path}")
    return {
        "objects": objects,
        "catalog": parts,
        "guides": guides,
        "aliases": aliases,
        "legStock": data["legStock"],
        "wiring": data["wiring"],
        "scopes": data["scopes"],
        "revisions": data["revisions"],
        "modelSha256": data["modelSha256"],
        "catalogSha256": hashes[Path("catalog.json")],
        "stats": stats,
        "library": list(library(root, hashes, parts)),
        "checks": {
            k: [v["項目"], v["確認する情報"], 1 + i // 16]
            for i, (k, v) in enumerate(checks.items())
            if k in used
        },
    }, mesh


def downloads(hashes):
    """A shared index of the original downloadable files; no embedded CAD copies on the Web."""
    return {
        p.as_posix(): sha
        for p, sha in sorted(hashes.items())
        if p.parts[0] in ("docs", "electronics", "out", "FL", "LICENSES", "LICENSE", "catalog.json")
        and (p.suffix in DOWNLOADS or p.parts[0] in ("LICENSE", "LICENSES"))
    }


def offline(root, index):
    """Classic scripts work in browsers that forbid fetch and downloads between local files."""
    emitted = set()
    for path, sha in index.items():
        if sha in emitted:
            continue
        raw = (root / path).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == sha, path)
        yield Path("offline") / f"{sha}.js", f'tokogumaFile("{sha}","{encode(raw)}");\n'.encode("ascii")
        emitted.add(sha)


def build(root, data, hashes, manual_ids, font):
    from .bench import bench

    meta, packed = robot(root, data, hashes)
    meta["manualIds"] = sorted(manual_ids)
    leg, mesh, extra = bench(root, data, meta, font)
    outputs = {Path(k): v for k, v in extra.items()}
    require(not outputs.keys() & hashes.keys(), "generated file shadows original")
    index = downloads(hashes | {p: hashlib.sha256(raw).hexdigest() for p, raw in outputs.items()})
    loader = script(root, "files.js")
    marker = "/* DOWNLOADS */ {}"
    require(loader.count(marker) == 1, "download index")
    files = loader.replace(marker, inline(index))
    outputs[Path("index.html")] = render(root, "index.html", "app.css", ROBOT, meta, packed, files)
    outputs[Path("fl.html")] = render(root, "fl.html", "fl.css", BENCH, leg, mesh, files)
    return outputs, files, index
