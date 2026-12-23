"""Run one generated transient deck in a fresh ngspice process."""

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TI_SHA256 = "c8c9f70ef654a99492c3f37f993152bef4dada53256f055e3ca945ed4949c665"
TPS_SHA256 = "9238ea72f784831d9715b5d121c92c39d99cb30f395a9a08122f6e566588b645"


@dataclass(frozen=True)
class Deck:
    name: str
    body: str
    probes: str
    stop: float
    step: float
    options: str = "reltol=0.0001 abstol=1p vntol=1u itl4=120"

    def text(self):
        return (
            f"tokoguma {self.name}  |  simulation only\n"
            f"{self.body.strip()}\n"
            f".options method=gear maxord=2 {self.options}\n"
            f".save {self.probes}\n"
            f".tran {self.step:.10g} {self.stop:.10g} 0 {self.step:.10g}\n"
            ".end\n"
        )


def waveform(raw: bytes, deck: Deck):
    """Native transient raw file. Reject partial plots even on a zero return code."""
    hdr, sep, data = raw.partition(b"Binary:\n")
    if not sep or len(hdr) > 65536:
        raise ValueError(f"{deck.name}: missing binary plot")
    fields, variables = hdr.decode().split("Variables:\n")
    info = dict(line.split(":", 1) for line in fields.splitlines() if ":" in line)
    columns = [s.split()[1].lower() for s in variables.splitlines()]
    n, m = int(info["No. Points"]), int(info["No. Variables"])
    if (
        info["Flags"].strip() != "real"
        or info["Plotname"].strip() != "Transient Analysis"
        or set(columns) != {"time", *deck.probes.lower().split()}
        or columns[0] != "time"
        or len(set(columns)) != m
        or len(data) != 8 * n * m
        or n < 2
    ):
        raise ValueError(f"{deck.name}: unexpected probes or incomplete data")
    a = np.frombuffer(data, dtype=np.float64).reshape(n, m)
    t = a[:, 0]
    if (
        not np.isfinite(a).all()
        or not (np.diff(t) > 0).all()
        or abs(t[0]) > deck.step
        or abs(t[-1] - deck.stop) > deck.stop * 1e-8
        or np.max(np.diff(t)) > deck.step * 1.001
    ):
        raise ValueError(f"{deck.name}: invalid or truncated transient")
    return dict(zip(columns, a.T, strict=True))


class Engine:
    def __init__(self, folder, executable="ngspice", tlv1805=None, tps25944l=None):
        tool = shutil.which(executable)
        if not tool:
            raise FileNotFoundError(f"ngspice not found at {executable!s}")
        self.tool = Path(tool).resolve()
        version = subprocess.check_output(
            [self.tool, "-n", "-v"], text=True, timeout=10
        )
        self.version = re.search(r"ngspice-[\d.]+", version).group()
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.models = {}
        for name, path, digest, package in (
            ("tlv1805", tlv1805, TI_SHA256, "SNOM764"),
            ("tps25944l", tps25944l, TPS_SHA256, "SLVMAA6"),
        ):
            if path is None:
                continue
            data = Path(path).read_bytes()
            if sha256(data).hexdigest() != digest:
                raise ValueError(f"Expected the original {name}.lib from TI {package}")
            self.models[name] = data

    def run(self, deck: Deck):
        text = deck.text()
        (self.folder / (deck.name + ".cir")).write_text(text)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "test.cir").write_text(text)
            cmd = [self.tool, "-b", "-r", "test.raw", "test.cir"]
            include = re.findall(r"^\.include (\w+)\.lib$", text, re.MULTILINE)
            if include:
                for name in include:
                    if name not in self.models:
                        raise ValueError(f"Missing {name.upper()} model")
                    (work / f"{name}.lib").write_bytes(self.models[name])
                (work / ".spiceinit").write_text("set ngbehavior=ps\n")
            else:
                cmd.insert(1, "-n")
            run = subprocess.run(
                cmd,
                cwd=work,
                capture_output=True,
                # Long pulse trains can exceed a
                # million output steps even before adaptive subdivision.
                timeout=3600
                if deck.stop / deck.step >= 1e6
                else 1800
                if deck.stop > 0.5
                else 600,
                check=False,
            )
            log = (run.stdout + run.stderr).decode(errors="replace")
            if (
                run.returncode
                or not (work / "test.raw").is_file()
                or re.search(
                    r"(^error|aborted|timestep too small|singular matrix|fatal|source stepping failed|transient op started)",
                    log,
                    re.IGNORECASE | re.MULTILINE,
                )
            ):
                (self.folder / (deck.name + ".log")).write_text(log)
                raise ValueError(f"{deck.name}: ngspice failed, see {deck.name}.log")
            return waveform((work / "test.raw").read_bytes(), deck)


def edges(t, value, level, rising=True):
    """Linear interpolation between adjacent samples on a nonuniform grid."""
    above = value >= level
    i = np.flatnonzero((above[1:] != above[:-1]) & (above[1:] == rising))
    return t[i] + (level - value[i]) * (t[i + 1] - t[i]) / (value[i + 1] - value[i])


def truncate(w, nodes, ceiling):
    """Stop at the earliest linearly interpolated crossing on any bus."""
    t = w["time"]
    hits = [edges(t, w[key], ceiling) for key in nodes]
    if any(w[key][0] >= ceiling for key in nodes):
        raise ValueError("initial voltage at or above ceiling")
    end = min((v[0] for v in hits if v.size), default=None)
    if end is None:
        return w, False
    cut = np.searchsorted(t, end)
    return {k: np.append(v[:cut], np.interp(end, t, v)) for k, v in w.items()}, True
