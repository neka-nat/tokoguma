"""Tokoguma RS02 × 12, with an on-board 10S pack. Offline engineering tools."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import records

BASE = Path("out/main")


def check(directory=BASE / "check"):
    from .onboard.verify import check as check_geometry

    check_geometry(directory)


def build(out=BASE):
    from .onboard import bill, export, invalidate_audit, loads, placements, power

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    invalidate_audit(out)
    export.build_cad(out)
    bill.save(out / "bom")
    placements.write(out)
    mass = loads.report(out / "analysis")
    power.save(out / "analysis", mass.kg)
    records.templates(out / "templates")
    print("CAD exported. Hardware UNTESTED.", out)


def info():
    from .onboard import loads, power
    from .params import P

    print("Common body halves x 2 | printed controller deck and detachable battery tray")
    print("RobStride RS02 x 12 | 10S reference pack | PWR1 interlocks and precharge | PDB1 choppers and 12 V | PD1 USB-C")
    b = P.body
    print(
        f"MISUMI {b.rail_code} x {len(b.rail_axes)}, "
        f"rail centres {2 * b.rail_y:g} x {b.upper_z - b.lower_z:g} mm (Y x Z)"
    )
    print(f"Hip spacing {2 * P.hip_x:g} mm, nominal track {2 * P.foot_y:g} mm")
    total = loads.report()
    pulse = next(r for r, _ in power.regen(total.kg) if r["case"] == "PDB1_concentrated")
    print(f'100 mm descent, one branch in {pulse["pulse_ms"]} ms: {pulse["peak_v"]:.2f} V {pulse["status"]}')
    print("Discrete, static samples only. Hardware UNTESTED.")


def main():
    cli = argparse.ArgumentParser(
        prog="tokoguma",
        description=__doc__,
    )
    commands = cli.add_subparsers(dest="action")
    commands.add_parser("info", help="show the frame, mass, support and regeneration estimates")
    for action, message in (
        ("build", "export the robot, tooling, lists and calculations"),
        ("audit", "check exported files against the design"),
        ("check", "sample interference and service clearances"),
        ("guide", "render assembly views in Blender"),
    ):
        cmd = commands.add_parser(action, help=message)
        cmd.add_argument(
            "directory", type=Path, nargs="?", default=BASE, help="output directory (default out/main)"
        )
    inspect = commands.add_parser("inspect", help="reduce one external capture, never enable hardware")
    inspect.add_argument("kind", choices=records.SCHEMAS)
    inspect.add_argument("csv", type=Path)
    inspect.add_argument("--voltage-error-v", type=float)
    inspect.add_argument("--max-gap-us", type=float)
    inspect.add_argument("--stop-limit-us", type=float)
    inspect.add_argument("--current-error-a", type=float, help="PD, U2 or F5 probe error bound, in amperes")
    inspect.add_argument("--min-load-s", type=float, help="required continuous PD load interval, in seconds")
    inspect.add_argument("--temperature-error-c", type=float, help="PD thermal probe error bound in °C")
    inspect.add_argument("--max-gap-s", type=float, help="maximum gap in a slow PD temperature record")
    ns = cli.parse_args()
    if ns.action == "inspect":
        try:
            if ns.kind not in ("pd", "pd-temp") and ns.min_load_s is not None:
                cli.error("--min-load-s applies only to pd and pd-temp")
            if ns.kind not in ("pd", "pd-temp", "u2", "f5") and ns.current_error_a is not None:
                cli.error("--current-error-a applies only to pd, pd-temp, u2 and f5")
            if ns.kind != "pd-temp" and (ns.temperature_error_c is not None or ns.max_gap_s is not None):
                cli.error("--temperature-error-c and --max-gap-s apply only to pd-temp")
            if ns.kind == "pd-temp":
                if any(x is not None for x in (ns.max_gap_us, ns.voltage_error_v, ns.stop_limit_us)):
                    cli.error("pd-temp accepts seconds and temperature errors only")
                if None in (ns.temperature_error_c, ns.max_gap_s, ns.current_error_a, ns.min_load_s):
                    cli.error("pd-temp requires --temperature-error-c, --max-gap-s, --current-error-a and --min-load-s")
                result = records.inspect_pd_temp(
                    ns.csv, temperature_error=ns.temperature_error_c, max_gap=ns.max_gap_s,
                    current_error=ns.current_error_a, min_load_s=ns.min_load_s,
                )
            elif ns.kind in ("pd", "u2", "f5"):
                if ns.stop_limit_us is not None:
                    cli.error("--stop-limit-us applies only to power")
                if None in (ns.max_gap_us, ns.voltage_error_v, ns.current_error_a):
                    cli.error(f"{ns.kind} requires --voltage-error-v, --current-error-a and --max-gap-us")
                probes = dict(max_gap=ns.max_gap_us, voltage_error=ns.voltage_error_v,
                              current_error=ns.current_error_a)
                if ns.kind == "pd":
                    if ns.min_load_s is None:
                        cli.error("pd requires --min-load-s")
                    result = records.inspect_pd(ns.csv, min_load_s=ns.min_load_s, **probes)
                elif ns.kind == "u2":
                    result = records.inspect_u2(ns.csv, **probes)
                else:
                    result = records.inspect_f5(ns.csv, **probes)
            elif ns.kind == "power":
                if ns.max_gap_us is None or ns.voltage_error_v is None:
                    cli.error("power requires --voltage-error-v and --max-gap-us")
                result = records.inspect_power(
                    ns.csv,
                    voltage_error=ns.voltage_error_v,
                    max_gap=ns.max_gap_us,
                    stop_limit=ns.stop_limit_us,
                )
            else:
                if any(x is not None for x in (ns.max_gap_us, ns.voltage_error_v, ns.stop_limit_us)):
                    cli.error("power flags apply only to a power capture")
                result = records.inspect_slow(ns.csv, ns.kind)
        except (OSError, ValueError) as err:
            cli.error(str(err))
        print(json.dumps(result, indent=2, allow_nan=False))
        if result["issues"]:
            raise SystemExit(1)
        return

    if ns.action == "build":
        build(ns.directory)
    elif ns.action == "check":
        check(ns.directory / "check")
    elif ns.action == "audit":
        from .onboard.audit import audit

        audit(ns.directory)
    elif ns.action == "guide":
        import subprocess

        subprocess.run(["bash", "tools/render_all.sh", str(ns.directory.resolve())], check=True)
    else:
        info()
