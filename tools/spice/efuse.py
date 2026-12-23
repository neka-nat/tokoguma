"""Optional TPS25944L transient model of PDB1. No power or equipment access.

The vendor library models U2 only. U1 and PD1 are sensitivities, not
closed-loop converters. Never use an internal model node as a test point.
"""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from tokoguma.onboard import pd
from tokoguma.onboard.pdb1 import W13_LEAD_MM, W13_TOL_MM

from .controller import FALL_MS, FAULT_MS, LOAD_MS
from .engine import Deck, edges

# Relative to the start of the U1 output stimulus, not battery insertion.
END_MS = 115
OPTIONS = "reltol=0.001 abstol=1n vntol=10u itl4=300"
PROBES = (
    "v(reg) v(vin) v(en) v(ovp) v(sw) v(j2) v(pd) v(imon) i(vprobe) i(lw13) "
    "v(xu2.time_out) v(xu2.otsd) v(xu2.enable) v(xu2.ovpb) v(xu2.fasttrip)"
)


@dataclass(frozen=True)
class Efuse:
    name: str
    mode: str = "load"
    usb_a: float = 5
    load_ms: float = LOAD_MS
    cap_uf: float = 470
    rise_ms: float = 1
    limit_a: float = pd.U1_A
    sag_v: float = 0
    hot_wire: bool = False
    step_us: float = 1

    @property
    def supply(self):
        return pd.U1_LOW if self.hot_wire else pd.U1_V

    @property
    def watts(self):
        return self.usb_a * (pd.PI_MAX / 0.85 if self.hot_wire else 5.10 / 0.90)

    @property
    def wire(self):
        if self.hot_wire:
            return pd.copper(W13_LEAD_MM + W13_TOL_MM, 0.52, 80) + 4 * 0.020
        return pd.copper(W13_LEAD_MM, 0.52, 20) + 4 * 0.010


def cases():
    yield Efuse("u2_normal")
    for load in (1, 3, 5):
        yield Efuse(f"u2_early_{load}", usb_a=load, load_ms=0.2)
    for delay in (25, 30, 35):
        yield Efuse(f"u2_load_{delay}", load_ms=delay)
    for rise in (10, 30, 45):
        yield Efuse(f"u2_rise_{rise}", rise_ms=rise)
    yield Efuse("u2_large", cap_uf=2200, hot_wire=True)
    for load in (3, 5):
        yield Efuse(f"u2_large_early_{load}", cap_uf=2200, hot_wire=True,
                    load_ms=0.2, usb_a=load)
    yield Efuse("u2_overload", mode="overload", usb_a=0)
    yield Efuse("u2_uv", mode="uv")
    yield Efuse("u2_ov", mode="ov")
    # Independent hypothetical source ceilings. Not a prediction of U1 OLP.
    for ceiling, label in ((pd.U1_A, "rated"), (1.5 * pd.U1_A, "surge")):
        for sag in (0.1, 0.3, pd.U1_STEP):
            yield Efuse(f"u2_dip_{label}_{round(sag * 1000)}", mode="dip",
                        limit_a=ceiling, sag_v=sag)
        yield Efuse(f"u2_step_{label}", mode="step", limit_a=ceiling, sag_v=pd.U1_STEP)


def deck(p):
    if (
        p.mode not in ("load", "uv", "ov", "overload", "dip", "step")
        or not all(isfinite(x) and x > 0 for x in (
            p.supply, p.rise_ms, p.limit_a, p.cap_uf, p.load_ms, p.step_us
        ))
        or not 0 <= p.usb_a <= 5 or ((p.usb_a == 0) != (p.mode == "overload"))
        or not 0 <= p.sag_v < p.supply
        or ((p.sag_v > 0) != (p.mode in ("dip", "step")))
        or p.load_ms > LOAD_MS or p.rise_ms >= LOAD_MS
    ):
        raise ValueError("invalid eFuse sensitivity")
    rail, start, fault, end = p.supply, p.load_ms, FAULT_MS, FALL_MS
    disturbance = f"{END_MS}m {rail}"
    shunt = ""
    demand = f"0.5*(1-v(demand))+v(demand)*{p.watts}"
    if p.sag_v:
        t = start if p.mode == "step" else fault
        low = rail - p.sag_v
        disturbance = f"{t}m {rail} {t+.01}m {low} {t+.25}m {low} {t+.27}m {rail}"
    elif p.mode in ("uv", "ov"):
        v = 8 if p.mode == "uv" else 14.4
        disturbance = f"{fault}m {rail} {fault+1}m {v} {fault+4}m {v} {fault+5}m {rail}"
    elif p.mode == "overload":
        demand = "0.5"
        shunt = f"""
Vx ctrl 0 pwl(0 0 {fault}m 0 {fault+.1}m 1 {end}m 1 {end+.1}m 0)
Bx pd 0 i=v(ctrl)*v(pd)/2.8
"""
    body = f"""
.include tps25944l.lib
* Non-sinking U1 equivalent. TP6 = vin, TP3 = j2, TP5 = imon, TP4 = 0.
Vreg reg 0 pwl(0 0 100u 0 {p.rise_ms+.1}m {rail} {disturbance})
Bsource 0 vin i=max(0,min({p.limit_a:g},v(reg,vin)/.01))
C1 vin 0 {pd.C1_UF}u
Rpoly vin can 0.035
C2 can 0 {pd.C2_UF}u
R1 vin en {pd.R1_K:g}k
R2 en ovp {pd.R2_K:g}k
R3 ovp 0 {pd.R3_K:g}k
R4 ilim 0 {pd.R4_K:g}k
C3 slew 0 {pd.C3_NF}n
* Assumed 3 pF pin strays. PG and FLT open. No IMON bypass capacitor.
Cen en 0 3p
Cov ovp 0 3p
R5 imon 0 {pd.R5_K:g}k
Cpg pg 0 3p
Cflt flt 0 3p
* Subcircuit order per SLVMAA6. PGTH, DMODE, GND and PAD on PD_RTN.
XU2 en 0 pg ilim slew imon ovp 0
+ sw sw sw sw sw flt vin vin vin vin vin 0 0 TPS25944L_TRANS
Vprobe sw line 0
Rcu line j2 {pd.BOARD_OHM}
C4 j2 0 {pd.C4_UF}u
* Illustrative forward characteristic only, no credit for clamping.
D1 0 j2 SCH
.model SCH d(is=3u rs=.023 n=1.12)
Rw13 j2 wire {p.wire}
Lw13 wire pd 0.15u
Resr pd storage .03
Cpd storage 0 {p.cap_uf}u
Rleak pd 0 10meg
* PD1 input sensitivity only. No USB PD messages or Pi firmware.
Vload demand 0 pwl(0 0 {start}m 0 {start+.2}m 1 {end}m 1 {end+.2}m 0)
Bready ready 0 v=max(0,min(1,(v(pd)-6.5)/0.5))
Binput pd 0 i=v(ready)*({demand})/max(6.5,v(pd))
{shunt}
"""
    return Deck(p.name, body, PROBES, END_MS * 1e-3, p.step_us * 1e-6, OPTIONS)


def metrics(p, w):
    """Summarise the *complete* trace, including the time after unloading."""
    t = w["time"]
    vin, vo, remote = w["v(vin)"], w["v(j2)"], w["v(pd)"]
    i, monitor = w["i(vprobe)"], w["v(imon)"]
    if abs(remote[0]) > 0.1 or t[-1] < END_MS * 1e-3 - 1e-10:
        raise ValueError("expected empty PD1 input and complete TPS25944L run")

    def first(signal, level=0.5, rising=True):
        events = edges(t, signal, level, rising)
        return float(events[0] * 1e3) if events.size else None

    timer = first(w["v(xu2.time_out)"])
    thermal = first(w["v(xu2.otsd)"])
    fast = first(w["v(xu2.fasttrip)"])
    uv = first(w["v(xu2.enable)"], rising=False)
    ov = first(w["v(xu2.ovpb)"], rising=False)
    loaded = (t >= (LOAD_MS + 0.2) / 1000) & (t < FALL_MS / 1000)
    if not loaded.any():
        raise ValueError("missing observation window")
    high = edges(t, vo, 11)
    # Ignore ringing after tripping. Require a falling edge through 9 V,
    # a new 11 V crossing and at least 1 ms above 11 V at the end.
    low = edges(t, vo, 9, rising=False)
    recovered = (
        high.size >= 2 and high[0] < FAULT_MS / 1000
        and high[-1] < t[-1] - 0.001 and vo[-1] >= 11
        and np.any((low >= FAULT_MS / 1000) & (low < high[-1]))
    )
    at = (LOAD_MS + 3) / 1000
    peak = float(i.max())
    normal_end = vo[-1] >= 0.9 * p.supply
    # Reverse-current switching spikes vary with solver resolution. Neither
    # their peaks nor a Schottky clamping rating can be inferred here.
    return {
        "case": p.name,
        "status": (
            "U2_THERMAL" if thermal is not None else
            "U2_TIMEOUT" if timer is not None else
            "U2_OV" if ov is not None else
            "U2_UV" if uv is not None else
            "U2_FAST" if fast is not None else
            "U2_LOW" if not normal_end else
            "U2_PEAK" if peak >= pd.TRIP_LOW else "MODEL_ONLY"
        ),
        "peak_A": peak,
        "plateau_A": float(np.interp(at, t, w["i(lw13)"])),
        "PD_min_V": float(remote[loaded].min()),
        "TP5_at58_V": float(np.interp(at, t, monitor)),
        "TP5_peak_V": float(monitor.max()),
        "TP3_end_V": float(vo[-1]),
        "TP6_end_V": float(vin[-1]),
        "TP3_high_ms": float(high[0] * 1e3) if high.size else None,
        "TP3_again_ms": float(high[-1] * 1e3) if recovered else None,
        "fast_ms": fast,
        "timer_ms": timer,
        "thermal_ms": thermal,
        "uv_trip_ms": uv,
        "ov_trip_ms": ov,
        "supply_v": p.supply,
        "input_load_W": p.watts if p.usb_a else 0.5,
        "loop_mohm": p.wire * 1000,
    }
