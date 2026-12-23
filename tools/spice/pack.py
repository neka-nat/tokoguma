"""Two independent screens at J1. No BMS, cell, or TVS device model."""

from dataclasses import dataclass
from math import log

import numpy as np

from tokoguma.onboard import battery, pd, protection

from .board import length
from .engine import Deck, edges
from .midpoint import LOW_FRACTION, MIN_LOW_NS

# Both controls are low true, both drains share R32. RC-to-50% delay
# approximates the typical input falling/rising tPHL/tPLH at 10 mV OD.
R32 = 4700
C1_UF = 0.1
D1_MIN_V = 50.0
START = 100e-6
ENABLE_US = 5


@dataclass(frozen=True)
class Loss:
    name: str
    total_uf: float = 1
    leak_ma: float = 0
    open_ms: float = 10
    bleed: float = battery.BLEED
    vf: float = 0.6
    step_us: float = 10


def loss(p: Loss):
    """BMS output open while reverse-blocked VB is held high by regeneration."""
    if p.total_uf < C1_UF or p.leak_ma < 0 or p.open_ms <= 0:
        raise ValueError("invalid output interruption")
    end = START + p.open_ms * 1e-3
    body = f"""
.model BMS sw(ron=0.01 roff=1e12 vt=0.5 vh=0.01)
.model trip sw(ron=1 roff=1e12 vt=0.39725 vh=2.75m)
.model drain sw(ron=20 roff=1e12 vt=0.5 vh=0.001)
Vbat src 0 {battery.FULL_V}
Vctrl en 0 pwl(0 1 {START - 0.5e-6} 1 {START + 0.5e-6} 0 {end - 0.5e-6} 0 {end + 0.5e-6} 1)
Rout src out 0.15
Sout out pack en 0 BMS
Vblock block 0 48
* Lumped unwanted supply, from any source. No charge returned through Q1.
Bleak block pack i={p.leak_ma}m*max(0,min(1,v(block,pack)))
R84 pack 0 {p.bleed}
C1 pack 0 {C1_UF}u
{f"Ctail pack 0 {p.total_uf - C1_UF}u" if p.total_uf > C1_UF else ""}
* Constant D10 drop in the voltage range of interest.
Bd10 pack pack_d i=max(0,v(pack,pack_d)-{p.vf})/0.01
R81 pack_d uv {battery.TOP}
R82 uv ov {battery.MID}
R83 ov 0 {battery.LOW}
Vcc vcc 0 5
R32 vcc clear_n {R32}
Cpar clear_n 0 100p
Vlogic high 0 1
Suv high uvok uv 0 trip
Sov high ovbad ov 0 trip
Ruv uvok 0 100k
Rov ovbad 0 100k
Bunder req 0 v=1-v(uvok)
R1 req u 10k
Cdelay1 u 0 {18e-6 / (1e4 * log(2))}
R2 ovbad o 10k
Cdelay2 o 0 {29e-6 / (1e4 * log(2))}
Sunder clear_n 0 u 0 drain
Sover clear_n 0 o 0 drain
"""
    return Deck(
        p.name,
        body,
        "v(pack) v(uv) v(ov) v(clear_n) v(block) v(en)",
        end + 0.0002,
        p.step_us * 1e-6,
    )


def loss_metrics(p, w):
    t, pack, clear = w["time"], w["v(pack)"], w["v(clear_n)"]
    trip = battery.trip_v("UV", 0.3945, p.vf)
    if abs(pack[0] - battery.FULL_V) > 0.01 or clear[0] < 4.9 or clear[-1] < 4.9:
        raise ValueError("invalid loss or recovery bias")
    uv = edges(t, pack, trip, False)
    low, high = (edges(t, clear, 5 * LOW_FRACTION, rising) for rising in (False, True))
    if len(low) != len(high) or len(low) > 1:
        raise ValueError("unexpected CLEAR_N pulse sequence")
    width = (high[0] - low[0]) * 1e3 if low.size else None
    current = trip / p.bleed + (trip - p.vf) / (battery.TOP + battery.MID + battery.LOW)
    # Independent exact solution for R84 || divider with constant VF.
    r = 1 / (1 / p.bleed + 1 / (battery.TOP + battery.MID + battery.LOW))
    final = trip + (p.leak_ma / 1000 - current) * r
    estimate = (
        1e-3 * p.total_uf * r * log((pack[0] - final) / (trip - final))
        if final < trip
        else None
    )
    return {
        "case": p.name,
        "status": "CLEAR_LOW"
        if width is not None and width >= MIN_LOW_NS * 1e-6
        else "MISSED",
        "min_pack_V": pack.min(),
        "uv_V": trip,
        "min_clear_V": clear.min(),
        "hold_mA": current * 1000,
        "ideal_ms": estimate,
        "uv_ms": (uv[0] - START) * 1e3 if uv.size else None,
        "clear_ms": (low[0] - START) * 1e3 if low.size else None,
        "low_ms": width,
    }


@dataclass(frozen=True)
class Enable:
    name: str
    rise_us: float = 100
    source_ohm: float = 0.15
    loop_uh: float = 0.5
    control_uf: float = 10
    aux_uf: float = 5
    body_drop: float = 0.75
    step_ns: float = 20


def enable(p: Enable):
    """Open K1, unpowered converter inputs, no D1/D2 clipping or current limit.
    Peak values are an *unclamped demand*, never predicted clamped stresses.
    """
    lead = length("W10_pack") + length("W10_in")
    if min(p.rise_us, p.source_ohm, p.loop_uh, p.control_uf, p.aux_uf) <= 0:
        raise ValueError("invalid source or capacitance")
    body = f"""
Vsource src 0 pwl(0 0 {ENABLE_US}u 0 {ENABLE_US + p.rise_us}u {battery.FULL_V})
Rpack src line {p.source_ohm}
Rw10 line p {0.008 + 0.0104 * lead}
Lw10 p pack {p.loop_uh}u
R84 pack 0 {battery.BLEED}
C1 pack 0 {C1_UF}u
* Leading edge, Q1 approximated by a one-way path, no pump timing.
Bq1 pack block i=max(0,v(pack,block)-{p.body_drop})/0.01
C3 block 0 100n
RS1 block vb 0.0025
Rf5 vb ctrl 0.0196
Rf6 vb aux 0.078
C5 aux 0 1u
Rpath5 ctrl lead {pd.copper(1000 * length("W12"), 0.326, 20) + 0.018}
Lw12 lead dc5 {0.5 * length("W12")}u
Cctrl dc5 0 {p.control_uf}u
Rpath6 aux dc12 0.05
Caux dc12 0 {p.aux_uf}u
"""
    return Deck(
        p.name,
        body,
        "v(src) v(pack) v(block) v(vb) v(aux) v(dc5) i(lw10) i(lw12)",
        (p.rise_us + ENABLE_US + max(200, 10 * (p.source_ohm + 0.120) * p.control_uf)) * 1e-6,
        p.step_ns * 1e-9,
    )


def enable_metrics(p, w):
    t, pack = w["time"], w["v(pack)"]
    if max(abs(w[v][0]) for v in ("v(block)", "v(dc5)", "v(pack)")) > 0.01:
        raise ValueError("expected empty converter input")
    f5 = w["i(lw12)"]
    f6 = (w["v(vb)"] - w["v(aux)"]) / 0.078
    current = w["i(lw10)"]
    melt = [np.trapezoid(a * a, t) for a in (current, f5, f6)]
    exposed = [
        key
        for key, i2t in zip(("FMAIN", "F5", "F6"), melt, strict=True)
        if i2t >= protection.FUSES[key].melt_a2s
    ]
    return {
        "case": p.name,
        "status": "D1_RANGE"
        if pack.max() >= D1_MIN_V
        else "ABOVE_45V"
        if pack.max() > 45
        else "F5_PULSE"
        if melt[1] >= protection.F5_REVIEW_FRACTION * protection.FUSES["F5"].melt_a2s
        else "MODEL_ONLY",
        "open_peak_V": pack.max(),
        "block_V": w["v(block)"].max(),
        "peak_A": current.max(),
        "reverse_A": max(0.0, -current.min()),
        "f5_A": f5.max(),
        "f6_A": f6.max(),
        "main_A2s": melt[0],
        "f5_A2s": melt[1],
        "f5_pulse_fraction": melt[1] / protection.FUSES["F5"].melt_a2s,
        "f5_review": bool(melt[1] >= protection.F5_REVIEW_FRACTION * protection.FUSES["F5"].melt_a2s),
        "f6_A2s": melt[2],
        "melt_review": " ".join(exposed),
    }
