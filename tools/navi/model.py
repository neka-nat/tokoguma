"""Read the GLB 2 layout emitted by the tokoguma CAD exporter."""

import base64
import gzip
import json
import struct
from collections import Counter, defaultdict

import numpy as np

from tools.catalog import require


def transform(n):
    require("matrix" not in n and np.allclose(n.get("scale", [1, 1, 1]), 1), n["name"])
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    require(abs(x * x + y * y + z * z + w * w - 1) < 1e-5, n["name"] + " rotation")
    mat = np.eye(4)
    mat[:3, :3] = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]
    mat[:3, 3] = np.asarray(n.get("translation", [0, 0, 0])) * 1000
    return mat


def geometry(blob, resolve, prefix=()):
    magic, version, length, n, typ = struct.unpack_from("<4sIII4s", blob)
    require((magic, version, length, typ) == (b"glTF", 2, len(blob), b"JSON"), "raw GLB required")
    m = json.loads(blob[20 : 20 + n])
    require(struct.unpack_from("<I4s", blob, 20 + n) == (len(blob) - n - 28, b"BIN\x00"), "GLB BIN")
    buf = memoryview(blob)[28 + n :]
    require(m["buffers"] == [{"byteLength": len(buf)}], "expected embedded GLB data")

    def data(i, *, indices=False):
        require(0 <= i < len(m["accessors"]), "accessor")
        a = m["accessors"][i]
        require(0 <= a["bufferView"] < len(m["bufferViews"]), "buffer view")
        v = m["bufferViews"][a["bufferView"]]
        if indices:
            require(a["type"] == "SCALAR" and a["componentType"] in (5123, 5125), "triangle indices")
        else:
            require(a["type"] == "VEC3" and a["componentType"] == 5126, "position or normal")
        cols = 1 if indices else 3
        dt = np.dtype({5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]])
        width = dt.itemsize * cols
        require(v.get("byteStride", width) == width and v["buffer"] == 0 and "sparse" not in a, "layout")
        off = a.get("byteOffset", 0)
        require(0 <= off < off + a["count"] * width <= v["byteLength"], "bounds")
        start = v.get("byteOffset", 0)
        require(0 <= start < start + v["byteLength"] <= len(buf), "buffer view")
        return np.frombuffer(buf, dt, a["count"] * cols, off + start).reshape(-1, cols)

    nodes = m["nodes"]
    (root,) = m["scenes"][m.get("scene", 0)]["nodes"]
    require(0 <= root < len(nodes) and "mesh" not in nodes[root], "expected CAD root")
    top = nodes[root]
    # Keep CAD Z up. Ignore only the root's Z up -> glTF Y up turn.
    require(
        np.allclose(transform(top), [[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]]),
        "unexpected CAD axes",
    )
    groups = defaultdict(list)
    leaf_paths = []
    ids = {}
    visits = set()
    colors = [
        (np.clip(np.array(mat["pbrMetallicRoughness"]["baseColorFactor"][:3]), 0, 1) ** (1 / 2.2) * 255)
        .round()
        .astype("u1")
        for mat in m["materials"]
    ]
    triangles = 0
    primitives = 0
    points = 0

    def walk(i, parent, path):
        nonlocal triangles, primitives, points
        require(0 <= i < len(nodes) and i != root, "invalid node")
        require(i not in visits, "unexpected shared child")
        visits.add(i)
        node = nodes[i]
        require("/" not in node["name"], "invalid path")
        path = path + (node["name"],)
        tr = parent @ transform(node)
        for child in node.get("children", []):
            walk(child, tr, path)
        if "mesh" not in node:
            return
        require(0 <= node["mesh"] < len(m["meshes"]), "invalid mesh")
        key, kind, lines, step, title, loc = resolve(path, i)
        info = {
            "id": key,
            "scope": path[0],
            "kind": kind,
            "lines": lines,
            "step": step,
            "title": title,
            "loc": loc,
        }
        require(ids.setdefault(key, info) == info, "conflicting group " + key)
        leaf_paths.append((path, key))
        for p in m["meshes"][node["mesh"]]["primitives"]:
            # OCP also exports the pole of the spherical foot as a single GL_POINTS marker.
            if p.get("mode") == 0 and path[-1] == "R10_assumed":
                require(m["accessors"][p["indices"]]["count"] == 1, "foot pole")
                points += 1
                continue
            require(p.get("mode", 4) == 4, key)
            a = p["attributes"]
            pos = data(a["POSITION"]) @ tr[:3, :3].T * 1000 + tr[:3, 3]
            norm = data(a["NORMAL"]) @ tr[:3, :3].T
            indices = data(p["indices"], indices=True).reshape(-1)
            require(0 <= p["material"] < len(colors), "invalid material")
            require(len(indices) % 3 == 0 and indices.max() < len(pos) and len(norm) == len(pos), key)
            triangles += len(indices) // 3
            primitives += 1
            groups[key].append((pos, norm, colors[p["material"]], indices))

    for child in top["children"]:
        walk(child, np.eye(4), prefix)
    require(len(visits) == len(nodes) - 1, "unreachable node")
    packed = bytearray()
    objects = []
    total_vertices = 0
    err = 0.0
    for key, parts in groups.items():
        pos = np.vstack([p for p, n, c, i in parts])
        norm = np.vstack([n for p, n, c, i in parts])
        col = np.vstack([np.broadcast_to(c, p.shape) for p, n, c, i in parts])
        lo = pos.min(axis=0)
        hi = pos.max(axis=0)
        # Local origin prevents overflow at long limb extremities.
        origin = ((hi + lo) * 0.5).round(4)
        scaled = ((pos - origin) * 100).round()
        require(
            np.isfinite(pos).all()
            and np.isfinite(norm).all()
            and np.abs(scaled).max() < 32768
            and len(pos) < 65536,
            key,
        )
        xyz = scaled.astype("<i2")
        err = max(err, float(np.abs(xyz.astype(float) / 100 + origin - pos).max()))
        total_vertices += len(pos)
        normal = np.clip(np.round(norm * 127), -127, 127).astype("i1")
        pts = np.column_stack([xyz.view("u1").reshape(-1, 6), normal.view("u1"), col]).tobytes()
        ix = []
        start = 0
        for po, no, c, idx in parts:
            ix.append(idx.astype("u4") + start)
            start += len(po)
        el = np.concatenate(ix)
        require(int(el.max()) < start, key)
        obj = dict(
            ids[key],
            offset=len(packed),
            count=len(el),
            n=len(pos),
            o=origin.tolist(),
            lo=lo.round(3).tolist(),
            hi=hi.round(3).tolist(),
        )
        objects.append(obj)
        packed.extend(pts)
        packed.extend(el.astype("<u2").tobytes())
        while len(packed) % 4:
            packed.append(0)
    stats = {
        "nodes": len(nodes),
        "leaves": len(leaf_paths),
        "unique_paths": len({p for p, k in leaf_paths}),
        "primitives": primitives,
        "ignored_points": points,
        "vertices": total_vertices,
        "triangles": triangles,
        "objects": len(objects),
        "bytes": len(packed),
        "error_mm": round(err, 6),
        "kinds": dict(Counter(o["kind"] for o in objects)),
    }
    return objects, packed, stats, leaf_paths


def encode(buf):
    return base64.b64encode(gzip.compress(buf, compresslevel=6, mtime=0)).decode("ascii")
