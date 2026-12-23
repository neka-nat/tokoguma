"""Physical selections in the assembled robot. Node numbers belong to one GLB only."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isclose

from . import boards, pdb1, pwr1

SCHEMA = "tokoguma.placements/1"
INDEX = "bom/placements.json"
INPUTS = (
    "glb/robot.glb",
    "bom/parts.csv",
    "bom/purchases.csv",
    "bom/frame_slots.csv",
    "bom/wire_stock.csv",
    "bom/routes.csv",
    "bom/terminations.csv",
)
# Consumables, loose terminals, tools and external equipment have no separate solid.
BOM_ONLY = frozenset(
    [
        "SM_crimp",
        "SM_tie",
        "W10_crimp",
        "W10_seal",
        "W12_aux",
        "XH",
        "XH_crimp",
        "XT",
        "branch",
        "can_end",
        "charger",
        "gpio_crimp",
        "harness",
        "lug",
        "shield",
    ]
)


@dataclass(frozen=True)
class Place:
    """One click target. Keys are semantic, members are paths within the CAD unit."""

    scope: str
    key: str
    parts: str | dict[str, int]
    steps: str
    members: tuple[str, ...] = ()
    kind: str = "part"
    leg: str = ""
    side: str = ""
    paired_with: str = ""

    def record(self):
        counts = {self.parts: 1} if isinstance(self.parts, str) else self.parts
        name = f"{self.scope}/{self.key}"
        steps = self.steps.split()
        if not counts or not steps or len(set(steps)) != len(steps):
            raise ValueError(f"{name}: missing parts or invalid steps")
        if any(type(qty) is not int or qty <= 0 for qty in counts.values()):
            raise ValueError(f"{name}: expected positive quantities")
        row = {
            "id": name,
            "scope": self.scope,
            "parent": name.rsplit("/", 1)[0],
            "partIds": list(counts),
            "kind": self.kind,
            "stepIds": steps,
            "geometry": [],
            "quantities": {} if self.kind == "datum" or self.paired_with else counts,
        }
        if self.leg:
            row["leg"] = self.leg
        if self.side:
            if self.side not in ("F", "B") or self.kind != "component":
                raise ValueError(f"{name}: invalid board side")
            row["side"] = self.side
        if self.paired_with:
            row["pairedWith"] = self.paired_with
        return row


def board(scope, name, step):
    """Collect each fitted reference once, including its pins, but never count clearances."""
    yield Place(scope, name, name, step + " wire", (f"{name}/{name}_FR4",), kind="board")

    def item(ref, labels, side=""):
        code = f"{name}/{ref}"
        members = tuple(f"{name}/{key}" for key in labels)
        if side:
            steps = step + " wire" if ref.startswith("J") else step
            return Place(scope, code, code, steps, members, "component", side=side)
        return Place(scope, code, name, step, members, "datum")

    if name == "PWR1":
        leads = defaultdict(list)
        for ref, label, *_ in pwr1.leads():
            leads[ref].append(label)
        for ref, part in pwr1.LAYOUT.items():
            if part.package == "M3":
                continue
            if part.package == "LeadPair":
                yield item(ref, leads[ref])
                continue
            yield item(ref, (ref, *leads[ref]), part.side)
            if part.package.startswith("CP_Radial"):
                yield item(ref + "_vent", [ref + "_vent"])
    elif name == "PDB1":
        for ref, coords in pdb1.CTRL_THT.items():
            labels = [f"{ref}_{i}" for i in range(1, len(coords) + 1)]
            if ref == "U1":
                labels.append("U1_RP50")
            else:
                yield item(ref + "_mated", [ref + "_mated"])
            yield item(ref, labels, "F")
        for ref in pdb1.CTRL_SMD:
            yield item(ref, [ref], "F")
        for n in range(1, 5):
            cap = f"C{n}06"
            yield item(cap, [cap, cap + "_1", cap + "_2"], "F")
            yield item(cap + "_vent", [cap + "_vent"])
            for ref, *_ in pdb1.branch_smd(n):
                yield item(ref, [ref], "F")
            for i, pair in enumerate(pdb1.terminals(n), 1):
                ref = f"J{n}0{i}"
                yield item(ref, [f"{ref}_{p}" for p in range(1, len(pair) + 1)])
    else:
        raise ValueError(name)


def leaves(doc):
    """Walk the exported tree once. Reject shared, orphaned or ambiguous nodes."""
    nodes = doc["nodes"]
    roots = doc["scenes"][doc.get("scene", 0)]["nodes"]
    if len(roots) != 1:
        raise ValueError("expected the assembled robot")
    seen = set()

    def visit(i, path):
        if type(i) is not int or not 0 <= i < len(nodes) or i in seen:
            raise ValueError(f"invalid or repeated GLB node {i}")
        seen.add(i)
        node = nodes[i]
        label = node.get("name", "")
        if not path and label != "tokoguma_10S":
            raise ValueError("expected the assembled robot")
        if not label or "/" in label:
            raise ValueError(f"invalid label at GLB node {i}")
        path = (*path, label)
        if "mesh" in node:
            if (
                node.get("children")
                or type(node["mesh"]) is not int
                or not 0 <= node["mesh"] < len(doc["meshes"])
            ):
                raise ValueError(f"invalid mesh at {path}")
            yield "/".join(path[1:]), i
        else:
            if not node.get("children"):
                raise ValueError(f"empty GLB node at {path}")
            for child in node["children"]:
                yield from visit(child, path)

    yield from visit(roots[0], ())
    if len(seen) != len(nodes):
        raise ValueError("unreachable GLB nodes")


def check_hips(doc, nodes):
    """Verify handedness against the exported hip origins (+X front, +Y left)."""
    from ..params import P

    for name in ("FL", "FR", "RL", "RR"):
        matches = [index for path, index in nodes if path == f"{name}/yoke_in"]
        if len(matches) != 1:
            raise ValueError(f"{name}: missing or repeated hip origin")
        node = doc["nodes"][matches[0]]
        expected = (
            P.hip_x if name[0] == "F" else -P.hip_x,
            P.body.hip_y if name[1] == "L" else -P.body.hip_y,
            0,
        )
        position = node.get("translation", ())
        if len(position) != 3 or not all(
            isclose(1000 * v, mm, abs_tol=1e-5) for v, mm in zip(position, expected, strict=True)
        ):
            raise ValueError(f"{name}: unexpected hip position {position}")


def cad_paths(model, prefix=""):
    for child in model.children:
        path = prefix + child.label
        if child.children:
            yield from cad_paths(child, path + "/")
        else:
            yield path


def bind(places, nodes):
    """Resolve registered CAD subtrees. Every member must match and every leaf has one owner."""
    rows, owners = {}, {}
    for place in places:
        row = place.record()
        key = row["id"]
        if key in rows:
            raise ValueError(f"duplicate placement {key}")
        rows[key] = row
        for member in place.members or (place.key,):
            path = f"{place.scope}/{member}"
            if path in owners:
                raise ValueError(f"duplicate member {path}")
            owners[path] = row

    missing = set(owners)
    for path, index in nodes:
        labels = path.split("/")
        matches = ["/".join(labels[:n]) for n in range(2, len(labels) + 1)]
        matched = [p for p in matches if p in owners]
        if len(matched) != 1:
            raise ValueError(f"{path}: expected one owner, got {matched}")
        member = matched[0]
        missing.discard(member)
        owners[member]["geometry"].append({"node": index, "path": path})
    if missing:
        raise ValueError(f"missing CAD members: {sorted(missing)}")
    # A CAD subtree such as FL/rod is not itself selectable. Link to the
    # containing unit unless the parent is also a selection (e.g. PWR1).
    for row in rows.values():
        if row["parent"] not in rows:
            row["parent"] = row["scope"]
    return [rows[key] for key in sorted(rows)]


def quantities(rows, expected):
    totals = Counter()
    pairs = set()
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError("duplicate placement id")
    for row in rows:
        key, parts = row["id"], row["partIds"]
        counts = row["quantities"]
        if not parts or len(set(parts)) != len(parts):
            raise ValueError(f"{key}: invalid part ids")
        if pair := row.get("pairedWith"):
            owner = by_id.get(pair)
            if pair in pairs or not owner or owner["quantities"] != {k: 1 for k in parts} or counts:
                raise ValueError(f"{key}: invalid pair {pair}")
            pairs.add(pair)
        elif row["kind"] == "datum":
            if counts:
                raise ValueError(f"{key}: datum consumes parts")
        elif set(counts) != set(parts) or any(type(q) is not int or q <= 0 for q in counts.values()):
            raise ValueError(f"{key}: invalid quantities")
        totals.update(counts)
    if totals != expected:
        raise ValueError(f"placement quantities: missing {expected - totals}, surplus {totals - expected}")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def generate(out):
    """Compare the native assembly, GLB and stock tables before writing the index."""
    from ..cad_audit import _glb
    from . import assembly

    def ids(table, key):
        with (out / "bom" / (table + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                yield r[key], int(r.get("qty", 1))

    doc = _glb(out / "glb/robot.glb")
    nodes = list(leaves(doc))
    check_hips(doc, nodes)
    native = Counter(cad_paths(assembly.robot()))
    exported = Counter(path for path, _ in nodes)
    if native != exported:
        raise ValueError(f"CAD/GLB labels disagree: {native - exported}, {exported - native}")
    rows = bind(assembly.placements(), nodes)
    expected = Counter()
    for table, key in (("parts", "name"), ("purchases", "id"), ("wire_stock", "route")):
        for name, count in ids(table, key):
            code = "wire/" + name if table == "wire_stock" else name
            if code in expected or count <= 0:
                raise ValueError(f"duplicate or invalid BOM line {code}")
            expected[code] = count
    for code in BOM_ONLY:
        if code not in expected:
            raise ValueError(f"missing BOM-only item {code}")
        del expected[code]
    for row in rows:
        if row["kind"] == "component":
            expected[row["partIds"][0]] = 1
    quantities(rows, expected)
    data = {
        "schema": SCHEMA,
        "hardware": "UNTESTED",
        "revisions": boards.REVISIONS,
        "sha256": {p: digest(out / p) for p in INPUTS},
        "bomOnly": sorted(BOM_ONLY),
        "occurrences": rows,
    }
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def write(out):
    (out / INDEX).write_bytes(generate(out))


def check(out):
    path = out / INDEX
    if path.read_bytes() != generate(out):
        raise ValueError(f"stale placement index: {path}")
    return digest(path)
