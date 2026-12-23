"""Read back the primary robot files, independently of the export path."""

import csv
import hashlib
import json
from collections import Counter
from itertools import chain
from math import isclose, isfinite

from build123d import import_step

from .. import fixture
from ..cad_audit import _glb, drawing
from ..files import mesh_volume
from . import (
    assembly,
    bill,
    invalidate_audit,
    loads,
    placements,
    power,
    profiles,
    wiring,
)
from .export import STEPS


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        fields = reader.fieldnames or []
        result = list(reader)
    if not result:
        raise ValueError(f"empty {path}")
    if len(set(fields)) != len(fields) or any(None in r or None in r.values() for r in result):
        raise ValueError(f"malformed {path}")
    return result


def check_table(path, expected, *keys):
    """Match every published field, allowing CSV rounding of numeric values."""
    actual = rows(path)
    expected = list(expected)
    if len(actual) != len(expected) or list(actual[0]) != list(expected[0]):
        raise ValueError(f"{path}: unexpected row count or columns")
    seen = set()
    for index, (row, target) in enumerate(zip(actual, expected, strict=True), start=2):
        key = tuple(row[k] for k in keys) if keys else (index,)
        if key in seen or not all(key):
            raise ValueError(f"{path}: duplicate or empty key {key}")
        seen.add(key)
        for field, value in target.items():
            if isinstance(value, float):
                if isfinite(value) and isclose(float(row[field]), value, abs_tol=1e-6, rel_tol=0):
                    continue
            elif row[field] == ("" if value is None else str(value)):
                continue
            raise ValueError(f"{path}: {key} {field} = {row[field]!r}, expected {value!r}")
    return actual


def check_calculations(folder, tables):
    """Match the generated tables, leaving measurement files outside the inventory."""
    hashes = {}
    for name, expected in tables:
        path = folder / f"{name}.csv"
        if path.name in hashes:
            raise ValueError(f"duplicate calculation: {path}")
        check_table(path, expected)
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def check_bom(folder):
    """Compare both cut lengths and the end-to-end conductor schedule."""
    ledger = check_table(folder / "purchases.csv", bill.purchase_rows(), "id")
    slots = check_table(folder / "frame_slots.csv", bill.slot_plan(), "rail", "slot", "from_front_mm")
    by_id = {row["id"]: int(row["qty"]) for row in ledger}
    if Counter(r["nut"] for r in slots) != {"HNTJ5-5": by_id["slot5"]}:
        raise ValueError("HFS slot nuts do not match installed hardware")
    wires = check_table(folder / "wire_stock.csv", wiring.stock(), "route")
    pins = check_table(folder / "terminations.csv", wiring.terminations(), "route", "wire")
    if Counter(p["route"] for p in pins) != Counter({r["route"]: len(r["awg_per_wire"].split()) for r in wires}):
        raise ValueError("wire quantities")
    parts = check_table(folder / "parts.csv", (p.row() for p in assembly.parts()), "name")
    if any(int(r["qty"]) <= 0 for r in ledger + parts):
        raise ValueError("non-positive quantity")
    return parts, ledger, wires


def inventory(files, expected):
    actual = {f.stem for f in files}
    if actual != expected:
        raise ValueError(f"missing {expected - actual} or stale {actual - expected} files")


def fabrication_id(unit, name):
    """Map an assembly label to its shop drawing, including handed parts."""
    if name == "yoke_in":
        return "yoke_in_L" if unit in ("FL", "RR") else "yoke_in_R"
    if name == "shank":
        return "shank_L" if unit in ("FL", "RL") else "shank_R"
    if name.endswith("_shoe"):
        return "M01"
    if name.startswith(("screen_side", "screen_end")):
        return name[:-1]
    if name in ("front_body", "rear_body"):
        return "body_half"
    if name.startswith(("front_", "rear_")):
        name = name.split("_", 1)[1]
    return {
        "crank": "M02",
        "lever_bush": "M03",
        "KFE_fin": "M04",
    }.get(name, name)


def check_robot(doc, parts, ledger, wires, masses):
    """Compare installed occurrences, not repeated submeshes or wire labels."""
    nodes = doc["nodes"]
    (root,) = doc["scenes"][doc.get("scene", 0)]["nodes"]
    items = Counter()
    routes = Counter()
    for index in nodes[root]["children"]:
        unit = nodes[index]
        for child in unit["children"]:
            name = nodes[child]["name"]
            if unit["name"] == "routing_datums":
                routes[name] += 1
            else:
                items[unit["name"], name] += 1
    if routes != Counter(r["route"] for r in wires):
        raise ValueError("robot.glb: wiring does not match wire_stock.csv")
    modelled = Counter((r["scope"], r["part"]) for r in masses if r["assumption"] != "allowance")
    if items != modelled or any(n != 1 for n in items.values()):
        raise ValueError("robot.glb: component list does not match mass.csv")

    made = Counter(fabrication_id(unit, name) for unit, name in items)
    for row in parts:
        if made[row["name"]] != int(row["qty"]):
            raise ValueError(f"robot.glb: {row['name']} count does not match parts.csv")

    # PDB1 occupies one board position and shares the four posts. W11 and RD1..4
    # each have a wire and one physical resistor. Never count both.
    names = Counter(name for _, name in items)
    counts = {r["id"]: int(r["qty"]) for r in ledger}
    installed = {
        "motor": names["M_HAA"] + names["M_HFE"] + names["M_KFE"],
        "W11": names["W11"],
        "W19": names["Pi_socket"],
        "W14": names["Pi_W14"],
        "RD": sum(names[f"RD{n}"] for n in range(1, 5)),
        "TS": sum(names[f"TS{n}"] for n in range(1, 6)),
        "pwr_post": sum(names[f"pwr_post{j}"] for j in range(6)),
        "W10": names["pack_plug"] + names["dock"],
        "stop": names["estop"],
        "stack": sum(names[f"stack{j}"] for j in range(4)),
        "feed_link": sum(names[f"XT{n}_F"] for n in range(1, 5)),
        "hot_fix": sum(n for k, n in names.items() if k.startswith("hot_bolt")),
        "belt": names["belt1"] + names["belt2"],
        "hub_mount": sum(n for k, n in names.items() if k.startswith("Hub_stand")),
        "pi_mount": sum(n for k, n in names.items() if k.startswith("Pi_stand")),
        "imu_mount": sum(n for k, n in names.items() if k.startswith("IMU_stand")),
        "PD1": names["PD1"],
        "hfs": sum(n for k, n in names.items() if k.endswith("_rail")),
        "end_fix": sum(n for k, n in names.items() if k.endswith(("_upper_end", "_lower_end"))),
        "join_fix": sum(n for k, n in names.items() if k.startswith("clamp_")),
        "deck_fix": sum(n for k, n in names.items() if k.startswith("deck_fix_") and k != "deck_fix_34_-1"),
        "deck_fix_short": names["deck_fix_34_-1"],
        "pdb_insert": sum(n for k, n in names.items() if k.startswith("pdb_insert")),
        **{k: names[k] for k in ("pack", "PDB1", "PWR1", "Pi", "Hub", "IMU", "reset", "start", "hot_ntc",
                                              "panel_link", "stop_link")},
    }
    if any(names[f"XT{n}_{h}"] != 1 for n in range(1, 5) for h in "FM"):
        raise ValueError("missing branch plug")
    fittings = Counter(n.get("name") for n in nodes if "mesh" in n)
    installed["button"] = installed["ring"] = names["start"] + names["reset"]
    installed["slot5"] = fittings["HNTJ5-5"]
    if installed["slot5"] != installed["join_fix"] or fittings["HNTJ5-4"]:
        raise ValueError("slot nut counts")
    for key, qty in installed.items():
        if counts.get(key) != qty:
            raise ValueError(f"robot.glb: {key} count {qty} does not match purchases.csv")


def check_parts(out, parts, sheets):
    """Read back either the installed parts or the separate assembly tooling."""
    steps = out / "step"
    names = {r["name"] for r in parts}
    prints = {r["name"] for r in parts if r["process"] == "print"}
    inventory((steps / "parts").glob("*.step"), names)
    inventory((out / "stl").glob("*.stl"), prints)
    inventory((out / "dxf").glob("*.dxf"), sheets)
    for row in parts:
        name = row["name"]
        solid = import_step(steps / "parts" / f"{name}.step")
        if (
            len(solid.solids()) != 1
            or not solid.is_valid
            or not isclose(solid.volume, 1000 * float(row["solid_cm3"]), rel_tol=1e-6)
        ):
            raise ValueError(name)
        if name in prints:
            size = [float(row[f"{c}_mm"]) for c in "xyz"]
            volume = mesh_volume(out / "stl" / f"{name}.stl", expected_size=size)
            if not isclose(volume, solid.volume, rel_tol=0.001):
                raise ValueError(name)
        if name in sheets:
            drawing(out / "dxf" / f"{name}.dxf", solid)
    return len(prints), len(sheets)


def audit(out):
    invalidate_audit(out)
    parts, ledger, wires = check_bom(out / "bom")
    points = check_table(out / "bom/routes.csv", bill.route_points(), "route", "n")
    if {w["route"] for w in wires} != {p["route"] for p in points}:
        raise ValueError("incomplete wiring")
    prints, sheets = check_parts(out, parts, {p.name for p in assembly.parts() if p.sheet})
    tooling = out / "tooling"
    jigs = fixture.parts()
    tools = check_table(tooling / "bom/parts.csv", (p.row() for p in jigs), "name")
    check_parts(tooling, tools, {p.name for p in jigs if p.sheet})
    jig = tooling / "glb/J02.glb"
    if [n.get("name") for n in _glb(jig)["nodes"] if "mesh" in n] != ["J02"]:
        raise ValueError("J02.glb: expected a single unmounted gauge plate")
    trial = _glb(tooling / "glb/frame_trial.glb")
    expected_trial = ["J05", "J06"] + ["HFS5", "HNTJ5-5", "washer_t1", "M5x12"] * 2
    if Counter(n.get("name") for n in trial["nodes"] if "mesh" in n) != Counter(expected_trial):
        raise ValueError("frame_trial.glb: check the two coupons and fastener stack")
    steps = out / "step"
    inventory(steps.glob("*.step"), set(STEPS.values()))
    ref = profiles.B.rail_code
    inventory((steps / "purchased").glob("*.step"), {ref})
    supplier = import_step(steps / "purchased" / f"{ref}.step")
    if not supplier.is_valid or len(supplier.solids()) != 1 or not isclose(
        supplier.volume, profiles.extrusion().volume, rel_tol=1e-6
    ):
        raise ValueError(f"profile check failed for {ref}")
    expected = json.loads((out / "bom/assemblies.json").read_text())
    stats = {}
    for key, name in STEPS.items():
        model = import_step(steps / f"{name}.step")
        if not model.is_valid or len(model.children) < 2 or model.volume <= 0:
            raise ValueError(name)
        solids = model.solids()
        if len(solids) != expected[key]["solids"] or not isclose(
            sum(q.volume for q in solids), expected[key]["volume_mm3"], rel_tol=1e-6
        ):
            raise ValueError(f"STEP count or volume changed in {name}")
        stats[key] = len(solids)
        print("STEP", name, stats[key], "solids", flush=True)
    views = set(STEPS) | {"layers", "body_open", "robot_open", "robot_crouch", "lower", "chassis_exploded"}
    inventory((out / "glb").glob("*.glb"), views)
    masses = rows(out / "analysis/mass.csv")
    for name in views:
        doc = _glb(out / "glb" / (name + ".glb"))
        if sum("mesh" in n for n in doc["nodes"]) != expected[name]["leaves"]:
            raise ValueError(f"GLB occurrence count changed in {name}")
        if name == "robot":
            check_robot(doc, parts, ledger, wires, masses)
    counts = {r["id"]: int(r["qty"]) for r in ledger}
    required = {
        "motor": 12, "W11": 1, "RD": 4, "TS": 5, "branch": 4, "pack": 1, "PDB1": 1, "PWR1": 1, "pwr_post": 6,
        "hfs": 4, "end_fix": 8, "join_fix": 4, "slot5": 4, "deck_fix": 3, "deck_fix_short": 1, "W14": 1,
        "pdb_insert": 4, "hub_mount": 4, "pi_mount": 4, "imu_mount": 4, "PD1": 1, "belt": 2,
        "pwr_floor": 6, "stop": 1, "stop_link": 1, "panel_link": 1, "button": 2, "ring": 2,
        "reset": 1, "start": 1, "hot_ntc": 1, "W19": 1, "XH_crimp": 15, "SM_crimp": 7,
        "feed_link": 4, "W10_crimp": 4, "W10": 2, "gpio_crimp": 8, "W12_aux": 1,
    }
    if any(
        counts.get(k) != q for k, q in required.items()
    ):
        raise ValueError("installed count")
    if any(not 0 < float(r["mass_g"]) < float("inf") for r in masses):
        raise ValueError("zero or invalid mass in the installed parts")
    legs = [
        [(r["part"], float(r["mass_g"])) for r in masses if r["scope"] == name]
        for name in ("FL", "FR", "RL", "RR")
    ]
    if not legs[0] or any(dict(q) != dict(legs[0]) for q in legs[1:]):
        raise ValueError("different part masses in mirrored legs")
    mass = sum(float(r["mass_g"]) for r in masses) / 1000
    plate_kg = sum(float(r["mass_g"]) for r in masses if r["part"] == "spreader") / 1000
    calculations = check_calculations(
        out / "analysis", chain(loads.tables(list(loads.screen())), power.tables(mass, plate_kg))
    )
    pulses = rows(out / "analysis/regen.csv")
    concentrated = next(row for row in pulses if row["case"] == "PDB1_concentrated")
    summary = {
        "status": "FILES_CHECKED",
        "single_parts": len(parts),
        "stl": prints,
        "dxf": sheets,
        "tooling": [row["name"] for row in tools],
        "jig_sha256": hashlib.sha256(jig.read_bytes()).hexdigest(),
        "glb": len(views),
        "assembly_solids": stats,
        "installed_items": len(counts),
        "routes": len(wires),
        "conductor_entries": len(rows(out / "bom/terminations.csv")),
        "estimated_kg": round(mass, 5),
        "analysis_sha256": calculations,
        "placements_sha256": placements.check(out),
        "frame": {"profile": ref, "quantity": counts["hfs"], "slot_nuts": counts["slot5"]},
        "regen_100mm_one_branch": {
            "pulse_ms": float(concentrated["pulse_ms"]),
            "peak_v": float(concentrated["peak_v"]),
            "status": concentrated["status"],
        },
        "hardware": "UNTESTED",
    }
    (out / "audit.json").write_text(json.dumps(summary, indent=2) + "\n")
    print({k: v for k, v in summary.items() if k != "analysis_sha256"})
    print(f"{len(calculations)} engineering tables checked")
    return summary
