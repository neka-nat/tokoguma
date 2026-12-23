"""Offline only. No instrument, relay, firmware or network access."""

import argparse
import csv
import json
from html import escape
from pathlib import Path

from .run import archive, output_path, run

# Keep a small offline companion for the examples linked from the report.
QUICK = {
    "xt10",
    "xt5",
    "four5",
    "rd_open",
    "filter_90_2200",
    "width_fast_5",
    "work_kfe_250",
    "work_cut_250",
    "work_cut_700",
    "xt10_ti",
    "filter_90_2200_ti",
    "nominal",
    "return_55",
    "return_late_55",
    "weld_0",
    "return_55_healthy",
    "feed_-1_65",
    "feed_-1_75",
    "feed_0_75",
    "test_load_open_4",
    "test_leg_short_4",
    "pickup_23",
    "edge_2.2_2",
    "edge_2.2_5",
    "edge_2.2_300",
    "load_edge_670_2.31_5",
    "load_edge_670_2.31_10",
    "end_edge_2",
    "bypass_end_edge_2",
    "end_edge_5",
    "end_load_216_5",
    "pi_load_670_5",
    "notch_2.09_2",
    "k2_32_32",
    "standby_32_20_0",
    "mid_left_1321",
    "mid_left_1335",
    "mid_left_1337",
    "mid_left_edge_2",
    "mid_left_edge_5",
    "mid_leak_39_300",
    "mid_leak_39_330",
    "mid_bounce_2.2_5",
    "mid_bounce_2.2_10",
    "mid_delay_100_125",
    "mid_after_1373",
    "loss_10_0",
    "loss_10_3",
    "long",
    "start_stiff_1",
    "start_large_1",
    "start_large_1000",
    "f5_470_1",
    "pd_normal",
    "pd_3A",
    "pd_previous",
    "pd_normal_2200_fast",
    "pd_heat_15",
    "pd_heat_33",
    "pd_boot_3_2200_fast_high",
    "pd_boot_1_470_fast_low",
    "assist_0.07_900_4",
    "assist_0.11_1000_0",
    "pd_early_470_slow",
    "pd_step_470",
    "pd_bridge",
    "pd_hotplug",
    "pd_short",
    "pd_overload",
}


EFUSE_QUICK = {
    "u2_normal", "u2_early_1", "u2_early_3", "u2_early_5", "u2_rise_45",
    "u2_large", "u2_overload", "u2_uv", "u2_ov", "u2_dip_rated_600", "u2_dip_surge_600",
}


def parse(value):
    if not value:
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        return float(value)
    except ValueError:
        return value


def report(folder):
    info = json.loads((folder / "run.json").read_text())
    rows = {}
    waves = {}
    groups = ["regen", "charge", "loss", "enable", "controller"]
    if info.get("tps25944l_sha256"):
        groups.append("efuse")
    for group in groups:
        with (folder / (group + ".csv")).open(encoding="utf-8-sig") as stream:
            rows[group] = [
                {k: parse(v) for k, v in row.items()}
                for row in csv.DictReader(stream)
                if not row["case"].endswith("_fine")
            ]
        for row in rows[group]:
            k = row["case"]
            if k in waves:
                raise ValueError(f"duplicate waveform {k}")
            waves[k] = folder / "waves" / (k + ".json")
    if len(waves) != info["cases"]:
        raise ValueError("incomplete waveform set")
    template = Path(__file__).with_name("report.html").read_text()
    for name, selected in (("index", waves.keys()), ("quick", (QUICK | EFUSE_QUICK) & waves.keys())):
        data = json.dumps(
            {
                "info": info,
                "rows": {
                    k: [r for r in v if r["case"] in selected] for k, v in rows.items()
                },
            },
            separators=(",", ":"),
            allow_nan=False,
        )
        # The full run exceeds the single-string limit in some browsers.
        # Stream one JSON block per case. Only decode the selected trace.
        first, last = template.split("WAVEFORMS")
        with (folder / f"{name}.html").open("w", encoding="utf-8") as stream:
            stream.write(first.replace("PAYLOAD", data.replace("<", "\\u003c")))
            for key, path in waves.items():
                if key not in selected:
                    continue
                raw = path.read_text()
                trace = json.loads(raw)
                if not trace.get("ms"):
                    raise ValueError(f"empty waveform {key}")
                stream.write(
                    f'<script id="trace-{escape(key)}" type="application/json">'
                    + raw.replace("<", "\\u003c")
                    + "</script>\n"
                )
            stream.write(last)
    archive(folder)


def main():
    parser = argparse.ArgumentParser(
        description="PWR1 / PDB1 offline transient screens"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("out/spice"),
        help="empty directory for results",
    )
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument(
        "--tlv1805", type=Path, help="optional original TI SNOM764 tlv1805.lib"
    )
    parser.add_argument(
        "--tps25944l", type=Path, help="optional original TI SLVMAA6 TPS25944L_TRANS.LIB"
    )
    args = parser.parse_args()
    folder = output_path(parser, args.out)
    if not 1 <= args.jobs <= 16:
        parser.error("use 1 to 16 workers")
    info = run(folder, args.ngspice, args.tlv1805, args.jobs, args.tps25944l)
    report(folder)
    print(
        f"{info['cases']} cases, {info['half_step_repeats']} repeats, {len(info['ramps'])} ramps"
    )
    print(f"Hardware UNTESTED. {folder / 'index.html'}")
    print(f"Examples only. {folder / 'quick.html'}")
    print(folder.with_name(folder.name + ".zip"))


if __name__ == "__main__":
    main()
