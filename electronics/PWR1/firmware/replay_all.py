"""Offline verification of all generated startup traces against a simulated U9."""

import argparse
import csv
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path


def traces(folder):
    info = json.loads((folder / "run.json").read_text())
    firmware = Path(__file__).resolve().parent
    for name in ("avr.c", "supervisor.h", "supervisor.c", "host.py", "test.c"):
        expected = info["inputs"][f"electronics/PWR1/firmware/{name}"]
        if sha256((firmware / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"regenerate traces after changing {name}")
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    sums = {name: digest for digest, name in (line.split("  ", 1) for line in lines)}
    if len(sums) != len(lines):
        raise ValueError("duplicate manifest entry")

    def checked(name):
        path = folder / name
        if sha256(path.read_bytes()).hexdigest() != sums.get(name):
            raise ValueError(f"stale trace or manifest entry: {name}")
        return path

    checked("run.json")
    with checked("charge.csv").open(encoding="utf-8-sig", newline="") as stream:
        cases = list(csv.DictReader(stream))
    paths = []
    for row in cases:
        name = row["case"]
        if not re.fullmatch(r"[a-z][a-zA-Z0-9_.-]*", name):
            raise ValueError("invalid case name")
        paths.append(
            (checked(f"adc/{name}.csv"), int(row["rechecks"]), int(row["vetoes"]))
        )
    if not paths or len({p for p, *_ in paths}) != len(paths):
        raise ValueError("missing or duplicate startup cases")
    return paths


def replay(verifier, firmware, trace):
    path, checks, vetoes = trace
    result = subprocess.run(
        [verifier, firmware, path], text=True, capture_output=True, timeout=120
    )
    line = result.stdout.rsplit("\n", 2)[-2] if result.stdout.endswith("\n") else ""
    match = re.fullmatch(
        r"(.+) (\d+) samples, (\d+) PB3 rechecks \((\d+) vetoes\), "
        r"max ADC to WDI ([.\d]+) us, max accepted recheck to PORTB ([.\d]+) us",
        line,
    )
    if result.returncode or not match or match[1] != str(path):
        raise ValueError(f"{path.name}: {result.stderr or result.stdout}")
    summary = tuple(map(int, match.group(2, 3, 4)))
    if summary != (550, checks, vetoes):
        raise ValueError(f"{path.name}: inconsistent sample or recheck count")
    return (*summary, float(match[5]), float(match[6]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("verifier", type=Path)
    parser.add_argument("elf", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 17), default=4)
    args = parser.parse_args()
    work = traces(args.folder)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(
            pool.map(lambda x: replay(args.verifier.resolve(), args.elf, x), work)
        )
    samples, rechecks, vetoes, watchdog, last = zip(*rows, strict=True)
    print(
        f"{len(rows)} traces, {sum(samples)} samples, {sum(rechecks)} rechecks, {sum(vetoes)} vetoes"
    )
    print(
        f"ADC to WDI <= {max(watchdog):.3f} us, accepted PB3 recheck to PORTB <= {max(last):.3f} us"
    )
    print("Simulation only. Hardware untested.")


if __name__ == "__main__":
    main()
