"""Refresh the public BOM tables and compact offline viewer from the CAD export."""

import argparse
import base64
import gzip
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


TABLES = ("parts", "purchases", "frame_slots", "machining", "wire_stock", "terminations")


def matrix(node):
    assert "matrix" not in node
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    R = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * x * y - 2 * w * z, 2 * x * z + 2 * w * y],
            [2 * x * y + 2 * w * z, 1 - 2 * (x * x + z * z), 2 * y * z - 2 * w * x],
            [2 * x * z - 2 * w * y, 2 * y * z + 2 * w * x, 1 - 2 * (x * x + y * y)],
        ]
    )
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = np.array(node.get("translation", [0, 0, 0])) * 1000
    assert "scale" not in node or np.allclose(node["scale"], 1)
    return T


def encode(source: Path):
    """Quantize positions to 0.01 mm for display. Normals and colors use one byte per channel."""
    glb = source.read_bytes()
    if glb[:4] != b"glTF" or struct.unpack_from("<II", glb, 4) != (2, len(glb)):
        raise ValueError("Expected a GLB 2.0 file from tokoguma build")
    n = struct.unpack_from("<I", glb, 12)[0]
    meta = json.loads(glb[20 : 20 + n])
    buf = memoryview(glb)[28 + n :]
    nodes = meta["nodes"]
    batches = {}

    def access(i):
        a = meta["accessors"][i]
        v = meta["bufferViews"][a["bufferView"]]
        offset = a.get("byteOffset", 0) + v.get("byteOffset", 0)
        k = {"VEC3": 3, "SCALAR": 1}[a["type"]]
        dtype = {5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
        assert v.get("byteStride", np.dtype(dtype).itemsize * k) == np.dtype(dtype).itemsize * k
        return np.frombuffer(buf, dtype, count=a["count"] * k, offset=offset).reshape(a["count"], k)

    def choice(group, key, label, rgb):
        def asrgb(h):
            return [int(h[i : i + 2], 16) for i in (0, 2, 4)]

        if group == "frame":
            if key.endswith("_body"):
                return key, asrgb("526f7b")
            if key == "deck":
                return "deck", asrgb("25a991")
            if key.endswith("_rail"):
                return "beam", asrgb("ea9932")
            if key.endswith("_end"):
                return key.split("_")[0] + "Fix", asrgb("c7d0d8")
            if "_HAA_" in key:
                return key.split("_")[0] + "Motor", asrgb("c3cbd3")
            if key.startswith("clamp_"):
                top = float(key.split("_")[-1]) > 0
                if label.startswith("HNTJ"):
                    return "nuts", asrgb("da982e")
                return ("upperBolt" if top else "lowerBolt"), asrgb("c6cdd8")
            if key.startswith("deck_fix_"):
                if label.startswith("brass"):
                    return "deckSeat", asrgb("dfab61")
                return ("rightBolt" if key.endswith("_-1") else "leftBolt"), asrgb("d4dbe3")
            if key.startswith("pdb_insert"):
                return "insert" + ("R" if key[-1] in "01" else "F"), asrgb("d7a655")
            return "devices", rgb
        if key == "battery_tray":
            return "battery_tray", asrgb("344d67")
        if key == "pack" and label != "output_control_area":
            return "battery", asrgb("374756")
        if key.startswith("belt"):
            return "straps", asrgb("141e26")
        if key.startswith(("lock", "pads")):
            return "straps", rgb
        if group in ("battery_mounts", "cassette"):
            return "battery", rgb
        if key.startswith("screen_"):
            return "side", asrgb("516e7a")
        if key == "spreader":
            return "radiator", asrgb("8a989f")
        if group == "cover":
            return "lid", rgb
        return group, rgb

    def read(index, T, group, key):
        node = nodes[index]
        m = T @ matrix(node)
        for i in node.get("children", []):
            read(i, m, group, key)
        if "mesh" not in node:
            return
        for f in meta["meshes"][node["mesh"]]["primitives"]:
            assert f.get("mode", 4) == 4
            p = access(f["attributes"]["POSITION"]) @ m[:3, :3].T * 1000 + m[:3, 3]
            n = access(f["attributes"]["NORMAL"]) @ m[:3, :3].T
            ix = access(f["indices"]).flatten()
            material = meta["materials"][f["material"]]["pbrMetallicRoughness"]["baseColorFactor"]
            rgb = (np.power(np.clip(material[:3], 0, 1), 1 / 2.2) * 255).astype("uint8")
            tag, c = choice(group, key, node.get("name", ""), rgb)
            batches.setdefault(tag, []).append((p, n, c, ix))

    # Ignore only the CAD-to-Y-up rotation on the GLB root. CAD Z is up.
    for sub in nodes[0]["children"]:
        g = nodes[sub]
        for i in g["children"]:
            read(i, matrix(g), g["name"], nodes[i]["name"])
    packed = b""
    report = {}
    for name, parts in batches.items():
        pos = np.vstack([p for p, n, c, ix in parts])
        normal = np.vstack([n for p, n, c, ix in parts])
        rgb = np.vstack([np.broadcast_to(c, (len(p), 3)) for p, n, c, ix in parts])
        assert np.max(abs(pos)) < 327 and len(pos) < 2**32
        base = 0
        indices = []
        for p, n, c, ix in parts:
            indices.append(ix.astype("uint32") + base)
            base += len(p)
        idx = np.concatenate(indices)
        assert len(idx) % 3 == 0 and idx.max() < base
        pts = (pos * 100).round().astype("<i2")
        norms = (normal * 127).round().astype("i1")
        elem = np.frombuffer(pts.tobytes(), dtype="u1").reshape(base, 6)
        octets = np.hstack((elem, norms.view("u1"), rgb.astype("u1"))).tobytes()
        indexdata = np.array(idx, dtype="<u4").tobytes()
        report[name] = dict(
            base=len(packed),
            n=base,
            count=len(idx),
            lo=pos.min(axis=0).round(3).tolist(),
            hi=pos.max(axis=0).round(3).tolist(),
        )
        packed += octets + indexdata
    payload = gzip.compress(packed, compresslevel=6, mtime=0)
    expected = {
        "front_body",
        "rear_body",
        "deck",
        "battery_tray",
        "beam",
        "nuts",
        "frontFix",
        "rearFix",
        "upperBolt",
        "lowerBolt",
        "rightBolt",
        "leftBolt",
        "insertR",
        "insertF",
        "deckSeat",
        "power",
        "electronics",
        "straps",
        "battery",
        "radiator",
        "side",
        "lid",
    }
    missing = expected - report.keys()
    if missing:
        raise ValueError(f"Missing body groups: {sorted(missing)}")
    return {
        "source": hashlib.sha256(glb).hexdigest(),
        "groups": report,
        "data": base64.b64encode(payload).decode("ascii"),
    }


def update(cad: Path, docs: Path, *, check: bool = False):
    exported = {f"{k}.csv": (cad / f"bom/{k}.csv").read_bytes() for k in TABLES}
    model = encode(cad / "glb/body.glb")
    js = json.dumps(model, separators=(",", ":"), allow_nan=False)
    exported["body.js"] = (
        "// Generated by tools/update_docs.py from body.glb\nwindow.tokogumaBody=" + js + ";\n"
    ).encode("utf-8")
    for name, content in exported.items():
        target = docs / name
        if check:
            if not target.is_file() or target.read_bytes() != content:
                raise ValueError(f"{name} is out of date. Run tools/update_docs.py")
        else:
            target.write_bytes(content)
    print(f"{len(TABLES)} tables and {len(model['groups'])} 3D groups {'checked' if check else 'updated'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify without writing any files")
    update(ROOT / "out/main", ROOT / "docs/main", check=parser.parse_args().check)
