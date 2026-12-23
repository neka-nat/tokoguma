"""PDB1 U2 and the W13 pair, referred to the isolated return.

Solve *uninterrupted demand* from a stiff 12 V source. Detect the first
break in that assumption after solving. No credit for U1 or U2 clipping,
timing guarantees, thermal shutdown, connector safety or PD negotiation.
"""

from dataclasses import dataclass
from itertools import product
from math import isfinite

import numpy as np

from tokoguma.onboard import pd
from tokoguma.onboard.pdb1 import W13_LEAD_MM, W13_TOL_MM

from .engine import Deck, edges

# Time zero is the start of U2 ramp control, excluding U1 and EN delays.
LOAD_MS = 55
FAULT_MS = LOAD_MS + 6
FALL_MS = LOAD_MS + 14
END_MS = FALL_MS + 6


@dataclass(frozen=True)
class Controller:
    name: str
    cap_uf: float = 470  # effective input capacitance of PD1, unknown
    mode: str = "normal"
    supply_v: float = pd.U1_V
    usb_a: float = 5.0
    usb_v: float = 5.1
    efficiency: float = 0.9
    bridge_mohm: float = 30
    contact_mohm: float = 10
    hot: bool = False
    slew_nf: float = pd.C3_NF
    slope: float = pd.slew()
    trip_a: float = pd.TRIP
    step_us: float = 3
    sag: bool = False

    @property
    def ohm(self):
        length = W13_LEAD_MM + (W13_TOL_MM if self.hot else 0)
        return pd.copper(length, 0.52, 80 if self.hot else 20) + self.contact_mohm * 0.004


def cases():
    yield Controller("pd_normal")
    yield Controller("pd_3A", usb_a=3)
    yield Controller("pd_bridge", usb_v=5, bridge_mohm=60)
    yield Controller("pd_high", usb_v=5.25, bridge_mohm=10, supply_v=pd.U1_HIGH)
    yield Controller("pd_overload", mode="overload", usb_a=0)
    yield Controller("pd_short", mode="short", usb_a=0, step_us=0.5)
    yield Controller("pd_hotplug", mode="hotplug", step_us=0.2)
    yield Controller("pd_no_load", usb_a=0)
    yield Controller("pd_previous", cap_uf=2200, supply_v=pd.U1_LOW, usb_v=pd.PI_MAX,
                     efficiency=0.85, contact_mohm=20, hot=True, trip_a=pd.TRIP_LOW,
                     slew_nf=10, slope=pd.slew(10 * 0.95, 12.05, 1.15))
    # High rail stresses start-up heat. Compare 15 and 33 nF at the
    # fastest ramp and sweep the early demand independently of start-up.
    for nf in (15, pd.C3_NF):
        yield Controller(
            f"pd_heat_{nf}", cap_uf=2200, supply_v=pd.U1_HIGH, usb_v=pd.PI_MAX,
            efficiency=0.85, contact_mohm=20, hot=True, trip_a=pd.TRIP_LOW,
            slew_nf=nf, slope=pd.slew(nf * 0.95, 12.05, 1.15),
        )
    for cap, (speed, slope), (rail, v), load in product(
        (100, 470, 1000, 2200), (("fast", pd.FAST), ("slow", pd.SLOW)),
        (("low", pd.U1_LOW), ("high", pd.U1_HIGH)), (1, 3),
    ):
        yield Controller(
            f"pd_boot_{load}_{cap}_{speed}_{rail}", cap_uf=cap, mode="early",
            usb_a=load, supply_v=v, usb_v=pd.PI_MAX, efficiency=0.85,
            contact_mohm=20, hot=True, trip_a=pd.TRIP_LOW, slope=slope,
        )
    for cap in (100, 470, 1000, 2200):
        yield Controller(f"pd_step_{cap}", cap_uf=cap, hot=True, sag=True,
                         supply_v=pd.U1_LOW, usb_v=pd.PI_MAX, efficiency=0.85,
                         contact_mohm=20, trip_a=pd.TRIP_LOW)
    for cap, mode in product((100, 470, 1000, 1500, 2200, 3300), ("normal", "early")):
        for name, slope in (("fast", pd.FAST), ("slow", pd.SLOW)):
            yield Controller(
                f"pd_{mode}_{cap}_{name}", cap_uf=cap, mode=mode, supply_v=pd.U1_LOW,
                usb_v=pd.PI_MAX, efficiency=0.85, contact_mohm=20, hot=True,
                slope=slope, trip_a=pd.TRIP_LOW,
            )


def deck(p):
    if (
        p.mode not in ("normal", "early", "overload", "short", "hotplug")
        or not all(isfinite(x) and x > 0 for x in (
            p.cap_uf, p.supply_v, p.usb_v, p.efficiency, p.bridge_mohm,
            p.contact_mohm, p.slew_nf, p.slope, p.trip_a, p.step_us,
        ))
        or not isfinite(p.usb_a) or p.usb_a < 0 or p.efficiency > 1
        or p.supply_v / p.slope >= LOAD_MS - 1
    ):
        raise ValueError("invalid controller sensitivity")
    # Independent USB supply error and harness loss. Use the same *source*
    # power for PD1 input, including heat in the USB-C bridge. The controlled
    # load fades in from 6.5 to 7 V for the early-start sensitivity only.
    rail = p.supply_v
    ron = pd.R_HOT if p.hot else pd.R_ON
    ramp = rail / p.slope
    delay = 0 if p.mode == "hotplug" else ramp
    start = {"early": 0.2, "hotplug": LOAD_MS + 0.02}.get(p.mode, LOAD_MS)
    limit = pd.fast_trip(p.trip_a)
    # PD1 is OFF before the external switch closes in the plug-in case.
    # The ideal source never sinks current. C1 and C2 are on its stiff side.
    gate = (
        f"Vgate gate 0 pwl(0 0 {LOAD_MS}m 0 {LOAD_MS + 0.002}m 1)"
        if p.mode == "hotplug" else "Vgate gate 0 1"
    )
    # Use a resistive shunt *only in simulation*. The results stop
    # representing the real circuit as soon as either device intervenes.
    fault = ""
    if p.mode in ("overload", "short"):
        r = 2.8 if p.mode == "overload" else 0.05
        fault = f"""
Vfault fault 0 pwl(0 0 {FAULT_MS}m 0 {FAULT_MS + 0.005}m 1 {FALL_MS}m 1 {FALL_MS + 0.005}m 0)
Bfault pd 0 i=v(pd)*v(fault)/{r}
"""
    load = 0 if p.mode in ("overload", "short") else p.usb_a
    step = f"0 0 {start}m 0 {start + 0.2}m 1 {FALL_MS}m 1 {FALL_MS + 0.2}m 0"
    sag = (
        f"0 {rail} {LOAD_MS}m {rail} {LOAD_MS + 0.01}m {rail - pd.U1_STEP} "
        f"{LOAD_MS + 0.25}m {rail - pd.U1_STEP} {LOAD_MS + 0.27}m {rail}"
        if p.sag else f"0 {rail} 30m {rail}"
    )
    ramp_source = (
        f"Vrise ramp 0 pwl(0 0 0.1m 0 {0.1 + delay}m {rail})" if delay else f"Vrise ramp 0 {rail}"
    )
    body = f"""
* Demand model, RP50-4812SAW/P and TPS25944L. No clipping or latch action.
Vrail rail 0 pwl({sag})
{ramp_source}
{gate}
Vload demand 0 pwl({step})
Vtrip trip 0 {p.trip_a}
Vfast fast 0 {limit}
Bpass rail sw i=max(0,min(v(rail),v(ramp))-v(sw))/{ron}
Vprobe sw line 0
Rcu line j2 {pd.BOARD_OHM}
C4 j2 0 {pd.C4_UF}u
Rw13 j2 wire {p.ohm - 0.001}
Lw13 wire mate 0.15u
Bcontact mate pd i=v(mate,pd)*(1p+1000*v(gate))
Rleak pd 0 10meg
Resr pd storage 0.03
Cpd storage 0 {p.cap_uf}u
* Idle draw of 0.5 W, arbitrary soft UV threshold. Not a converter model.
Bready ready 0 v=max(0,min(1,(v(pd)-6.5)/0.5))
Binput pd 0 i=v(ready)*(0.5*(1-v(demand))+v(demand)*{load*p.usb_v/p.efficiency})/max(6.5,v(pd))
* Port sensitivity, independent of the bridge resistance.
Bport port 0 v={p.usb_v}*v(ready)
Bpi pi 0 v=v(port)-{load * p.bridge_mohm / 1000}*v(demand)*v(ready)
{fault}
"""
    return Deck(
        p.name, body, "v(rail) v(j2) v(pd) v(port) v(pi) v(sw) v(trip) v(fast) i(vprobe) i(lw13)",
        END_MS * 1e-3, p.step_us * 1e-6,
    )


def longest(t, signal, threshold):
    """Longest uninterrupted time above threshold, and first timer expiry."""
    rises = edges(t, signal, threshold)
    falls = edges(t, signal, threshold, False)
    if signal[0] >= threshold:
        rises = np.r_[t[0], rises]
    if signal[-1] >= threshold:
        falls = np.r_[falls, t[-1]]
    spans = (falls - rises) * 1000
    expired = rises[spans >= pd.TIMER_MS]
    return float(max(spans, default=0)), float(expired[0] * 1000 + pd.TIMER_MS) if expired.size else None


def metrics(p, w):
    t, demand = w["time"], w["i(vprobe)"]
    if abs(w["v(pd)"][0]) > 0.1 or t[-1] < END_MS * 1e-3 - 1e-10:
        raise ValueError("expected an empty PD1 input and a complete run")
    over, timer = longest(t, demand, p.trip_a)
    fast = edges(t, demand, pd.fast_trip(p.trip_a))
    # Conservative demand flag only. A capacitor can source a short excursion.
    source = edges(t, demand, pd.U1_A - pd.HOUSEKEEPING_A)
    peak = float(demand.max())
    fault = p.mode in ("overload", "short")
    loaded = (t > (LOAD_MS + 0.2) / 1000) & (t < FALL_MS / 1000)
    loss = np.maximum(0, (w["v(rail)"] - w["v(sw)"]) * demand)
    ramp = p.supply_v / p.slope
    end = (0.1 + ramp) / 1000
    rise = t <= end
    # Include both endpoints. Use the average of the demand loss per
    # TI SLVSCE9D `10.2.2.5, not an inferred junction temperature.
    energy = mean = None
    if p.mode != "hotplug":
        energy = float(np.trapezoid(np.r_[loss[rise], np.interp(end, t, loss)], np.r_[t[rise], end]) * 1e3)
        mean = energy / ramp
    # At 85 °C the application example gives about 60 ms at 7.2 W.
    # Request a separate review outside the small comparison rectangle.
    heat = mean is not None and (mean >= 7.2 or ramp >= 60)
    pi = None if fault else float(w["v(pi)"][loaded].min())
    over_cap = pd.C1_UF + pd.C2_UF + pd.C4_UF + p.cap_uf > pd.U1_UF
    return {
        "case": p.name,
        "status": (
            "FAST_DEMAND" if fast.size else
            "TIMER_DEMAND" if timer is not None else
            "SUPPLY_DEMAND" if source.size else
            "CAP_REVIEW" if over_cap else
            "HEAT_REVIEW" if heat else
            "PI_DROP" if pi is not None and not pd.PI_MIN < pi <= pd.PI_MAX else
            "PULSE_REVIEW" if over > 0 else "MODEL_ONLY"
        ),
        "peak_A": peak, "over_ms": over, "timer_ms": timer,
        "fast_ms": float(fast[0] * 1e3) if fast.size else None,
        "source_ms": float(source[0] * 1e3) if source.size else None,
        "cap_review": over_cap, "PD_min_V": float(w["v(pd)"][loaded].min()),
        "pi_V": pi, "plateau_A": float(demand[(t > (LOAD_MS + 3) / 1000) & (t < (LOAD_MS + 4) / 1000)].mean()),
        "ramp_ms": ramp if mean is not None else None,
        "U2_ramp_mJ": energy, "U2_mean_W": mean, "heat_review": heat,
    }
