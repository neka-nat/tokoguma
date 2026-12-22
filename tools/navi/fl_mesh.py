"""The bench view splits the small hardware grouped in the full robot view."""

import json
import struct
from collections import Counter

import numpy as np

from tools.catalog import require, rows

from .bindings import resolver
from .model import geometry

LEGFILE = "out/main/glb/leg_module.glb"
AXES = {"HFE": "M01", "KFE": "M02"}
STANDALONE = {
    "rod/jam_A": ("ロッドナット A", "m6n"),
    "rod/jam_B": ("ロッドナット B", "m6n"),
    "rod/stud": ("全ねじ L140", "stud"),
    "foot/seat_3mm": ("足先の座 t3", "seat"),
    "foot/M6_insert_nominal": ("足先インサート", "m6i"),
    "axle": ("膝軸 M8×50", "axle"),
    "nut_washer": ("膝軸の座金", "axleW"),
    "knee_nut": ("緩み止めナット", "axleN"),
}
SPLITS = {
    **{
        "FL/" + axis + "_M4": [
            "FL/" + axis + "_M4",
            *["FL/" + axis + "_pin" + str(n) for n in (1, 2, 3)],
        ]
        for axis in AXES
    },
    "FL/rod/stud": ["FL/rod/stud", "FL/rod/jam_A", "FL/rod/jam_B"],
    "FL/foot/seat": ["FL/foot/seat_3mm", "FL/foot/M6_insert_nominal"],
    "FL/axle": ["FL/axle", "FL/nut_washer", "FL/knee_nut"],
}
LABELS = {
    "608_0": "軸受・内側",
    "608_1": "軸受・外側",
    "shim_inner": "内側 0.5 mm",
    "shim_outer_05": "外側 0.5 mm",
    "shim_outer_10": "外側 1.0 mm",
    "lever_spacer": "下腿側の座金",
    "crank_spacer": "クランク側の座金",
    "lever_pin": "下腿側の段付きねじ",
    "crank_pin": "クランク側の段付きねじ",
    "rod/PHS6_A": "ロッドエンド A",
    "rod/PHS6_B": "ロッドエンド B",
}


def expand(ids):
    return list(dict.fromkeys(sub for k in ids for sub in SPLITS.get(k, [k])))


def separate_pins(holes, blob):
    """Partition existing faces in local STEP coordinates. Keep the buffer and transforms intact."""
    size = struct.unpack_from("<I", blob, 12)[0]
    doc = json.loads(blob[20 : 20 + size])
    nodes = doc["nodes"]
    meshes = doc["meshes"]
    root = nodes[doc["scenes"][doc.get("scene", 0)]["nodes"][0]]
    children = root["children"]
    labels = {}
    for axis, key in AXES.items():
        (node,) = [nodes[i] for i in children if nodes[i]["name"] == axis + "_M4"]
        order = [h for h in holes if h["part"] == key and h["feature"] in ("output", "dowel")]
        require([h["feature"] for h in order] == ["output"] * 6 + ["dowel"] * 3, axis + " machining list")
        coords = np.array([[float(h["x_mm"]), float(h["z_mm"])] for h in order])
        require(
            np.allclose(coords[6:], [[10.3923048, -6], [0, 12], [-10.3923048, -6]]),
            axis + " pin numbering",
        )
        grouped = [[] for _ in order]
        idx = node["mesh"]
        require(sum(n.get("mesh") == idx for n in nodes) == 1, "shared mesh")
        for face in meshes[idx]["primitives"]:
            a = doc["accessors"][face["attributes"]["POSITION"]]
            lo, hi = np.array([a["min"], a["max"]]) * 1000
            centre = (lo + hi)[[0, 2]] / 2
            distances = np.linalg.norm(coords - centre, axis=1)
            near = np.flatnonzero(distances < 0.03)
            require(len(near) == 1, axis + " face without a unique machining centre")
            grouped[near[0]].append(face)
        require([len(v) for v in grouped] == [7] * 6 + [3] * 3, axis + " screw and pin faces")
        meshes[idx]["primitives"] = [face for group in grouped[:6] for face in group]
        for n, faces in enumerate(grouped[6:], 1):
            name = f"{axis}_pin{n}"
            copy = {**node, "mesh": len(meshes), "name": name}
            meshes.append({"primitives": faces})
            children.append(len(nodes))
            nodes.append(copy)
            labels[name] = {
                "site": axis + str(n),
                "metal": key,
                "x": float(coords[5 + n, 0]),
                "z": float(coords[5 + n, 1]),
            }
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary = blob[20 + size :]
    header = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(text) + len(binary), len(text), b"JSON")
    return header + text + binary, labels


def meshes(root, meta, data):
    lookup = resolver(data, module=True)
    original = (root / LEGFILE).read_bytes()
    shapes = {o["id"]: o for o in meta["objects"] if o["scope"] == "FL"}
    ordinary, _, stats, paths = geometry(original, lookup, ("FL",))
    require(stats["leaves"] == len(paths) == 46 and len(shapes) == len(ordinary) == 34, "leg count")
    for ob in ordinary:
        same = shapes[ob["id"]]
        require(
            same["lines"] == ob["lines"] and ob["step"] == same["step"] and ob["count"] == same["count"],
            "different leg placement",
        )
        require(np.allclose(np.array(ob["o"]) + [218.5, 48, 0], same["o"], atol=0.001), ob["id"] + " pose")
    divided, pins = separate_pins(rows(root / "docs/main/machining.csv"), original)

    def resolve(p, node):
        if p[1] in pins:
            sig = pins[p[1]]["site"]
            return (
                "FL/" + p[1],
                "buy",
                ["dowel"],
                "inner" if sig.startswith("HFE") else "outer",
                sig[:-1] + " ピン " + sig[-1],
                "左前脚",
            )
        orig, kind, keys, step, title, loc = lookup(p, node)
        sub = "/".join(p[1:])
        if sub in ("HFE_M4", "KFE_M4"):
            return orig, "buy", keys[:1], step, sub[:3] + " M4ねじ・座金", loc
        if sub in STANDALONE:
            title = STANDALONE[sub][0]
            orig = "FL/" + sub
        else:
            title = LABELS.get(sub, title)
        return orig, kind, keys, step, title, loc

    obj, data, report, new = geometry(divided, resolve, ("FL",))
    require(report["triangles"] == stats["triangles"] and report["objects"] == 45, "hardware split")
    parent = dict(paths)
    parent.update({("FL", name): "FL/" + name[:3] + "_M4" for name in pins})
    table = {b: parent[p] for p, b in new}
    verify = Counter()
    for o in obj:
        o["parent"] = table[o["id"]]
        require(o["id"] in expand([o["parent"]]), o["id"])
        verify[o["parent"]] += o["count"]
        sub = o["id"][3:]
        if sub in STANDALONE:
            o["stock"] = STANDALONE[sub][1]
        if sub in pins:
            o["pin"] = pins[sub]
            require(np.isclose(o["hi"][1] - o["lo"][1], 5), sub + " exposed projection")
    require(verify == Counter({o["id"]: o["count"] for o in ordinary}), "lost geometry")
    return ordinary, obj, data


def append_model(ident, title, triangles, color, packed, dims):
    points = np.asarray(triangles, dtype=float)
    require(points.ndim == 3 and points.shape[1:] == (3, 3) and np.isfinite(points).all(), ident + " data")
    pos = points.reshape(-1, 3)
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    require(np.allclose(hi - lo, dims, atol=0.055), ident + " orientation")
    centre = (lo + hi) / 2
    normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    normals /= np.maximum(lengths[:, None], 1.0e-12)
    rgba = np.broadcast_to(np.asarray(color, dtype="u1"), pos.shape)
    vertices = np.clip(np.rint((pos - centre) * 100), -32767, 32767).astype("<i2")
    norm = np.repeat((normals * 127).round().astype("i1"), 3, axis=0)
    values, inv = np.unique(
        np.column_stack((vertices.view("u1").reshape(-1, 6), norm.view("u1"), rgba)),
        axis=0,
        return_inverse=True,
    )
    require(len(values) < 65536 and np.max(dims) < 655, ident)
    obj = {
        "id": ident,
        "title": title,
        "kind": "fixture",
        "offset": len(packed),
        "count": len(pos),
        "n": len(values),
        "o": [0, 0, 0],
        "lo": (lo - centre).round(4).tolist(),
        "hi": (hi - centre).round(4).tolist(),
        "lines": [ident.split("/")[-1]],
        "parent": ident,
    }
    packed.extend(values.tobytes())
    packed.extend(inv.astype("<u2").tobytes())
    while len(packed) % 4:
        packed.append(0)
    return obj


def print_mesh(key, title, raw, packed, dims):
    t = np.dtype([("normal", "<f4", (3,)), ("pos", "<f4", (3, 3)), ("attr", "<u2")])
    triangles = np.frombuffer(raw, dtype=t, offset=84)
    require(len(triangles) == int.from_bytes(raw[80:84], "little"), key + " STL")
    return append_model(
        key if key.startswith("J") else "bed/" + key,
        title,
        triangles["pos"],
        [219, 128, 52],
        packed,
        dims,
    )


def jig_mesh(blob, packed, dims):
    """Add the machined gauge from the same CAD export as its drawing."""

    def resolve(path, node):
        require(path == ("J02",), "jig placement")
        return "J02", "fixture", ["J02"], "rod", "芯間治具 J02", "治具"

    (jig,), raw, _, _ = geometry(blob, resolve)
    require(np.allclose(np.array(jig["hi"]) - jig["lo"], dims, atol=0.01), "J02 dimensions")
    jig.update(offset=len(packed), parent="J02", stockIds=["jpin"])
    packed.extend(raw)
    return jig
