"""One return pulse on RL. Each closed XT adds a physical branch.

All DC-DC loads and pack absorption omitted. R/L are loop values. The
semiconductor approximations do not establish SOA, EMI or junction temperature.
"""

from dataclasses import dataclass, replace

import numpy as np

from tokoguma.bus import V_LIMIT, V_START, V_TARGET
from tokoguma.onboard import power, shunt

from .board import length
from .engine import Deck, edges, truncate

MASS_KG = 12.4711  # zero payload in analysis/tripod.csv, rounded to 0.1 g
PULSE_J = power.pulse_j(MASS_KG)
START = 100e-6
# One volt on these behavioral control nodes means "asserted".
MODELS = """
.model sw_cmp sw(ron=1 roff=1e10 vt=0 vh=7m)
.model sw_uv sw(ron=1 roff=1e10 vt=0.39725 vh=2.75m)
.model sw_en sw(ron=10 roff=1e10 vt=0.5 vh=0.001)
.model fw D(is=15n n=1.06 rs=0.0045 cjo=800p)
* STB100N10F7 surrogate. Moderate/hot channel, effective constant CGD.
.model ch NMOS(level=1 vto=3.5 kp=45 rd=0.005 rs=0.003)
Vlogic high 0 1
"""

COMPARATOR = """
* C103 and the positive feedback are external to both comparator models.
Scmp high cmd vs ref sw_cmp
Rlogic cmd 0 10k
Rdelay cmd step 1k
Cdelay step 0 360p
Bswitch sel 0 v=0.5+0.5*tanh(60*(v(step)-0.5))
Bactive active 0 v=0.5+0.5*tanh(20*(0.9-v(sd)))
Bhi bias out i=v(active)*v(sel)*0.1*tanh(v(bias,out)/3)
Blo out 0 i=v(active)*(1-v(sel))*0.1*tanh(v(out)/3)
Biq bias 0 i=(13u+122u*v(active))*tanh(v(bias))
"""
TI = "XU101 vs ref sd bias 0 out TLV1805"


@dataclass(frozen=True)
class Regen:
    name: str
    ms: float = 10
    branches: int = 0  # 0 = XT open, 1 = only the local pair, 4 = four intact feeds
    banks: int | None = None  # F1..4 intact on PWR1, even when downstream XTs are open
    source_ohm: float | None = None  # optional one-way supply on PWR1 main
    injection: str = "lumped"  # or haa/hfe/kfe/all in three-drive RL model
    cut: str = ""  # W1 (including W1P), W2 or W3 open before the pulse
    initial: float = V_START
    rd: float = power.RESISTOR
    esr: float = 0.030
    cap: float = shunt.LOCAL_MIN_MF
    motor_uf: float = 47
    loop_uh_m: float = 0.8
    edge_us: float = 10
    bias_uf: float = 0.67
    c_filter_pf: float = shunt.FILTER_PF
    corner: str = ""
    fault: str = ""
    vendor: bool = False
    step_us: float = 0.4
    joules: float = PULSE_J

    @property
    def intact(self):
        return self.branches if self.banks is None else self.banks

    @property
    def cut_current(self):
        return {"W1": "i(lmotorhaa)", "W2": "i(lmotorhfe)", "W3": "i(lmotor)"}[self.cut]

    @property
    def drives(self):
        return ("kfe",) if self.injection == "lumped" else ("haa", "hfe", "kfe")

    @property
    def sources(self):
        if self.injection == "all":
            return self.drives
        return ("kfe" if self.injection == "lumped" else self.injection,)


def values(corner):
    if not corner:
        return {
            "rh": shunt.RH,
            "rl": shunt.RL,
            "rf": shunt.RF,
            "ref": shunt.REF_V,
            "offset": 0,
            "hyst": 0.014,
        }
    if corner == "low":
        return min(shunt.corners(), key=lambda r: r["off_v"])
    if corner == "high":
        return max(shunt.corners(), key=lambda r: r["on_v"])
    raise ValueError(corner)


def sense(c_pf, vendor, corner=""):
    r = values(corner)
    return f"""
R104 bus vs {r["rh"]}
R105 vs 0 {r["rl"]}
R106 vs out {r["rf"]}
C103 vs 0 {c_pf}p
R107 out gate 47
R108 gate 0 {shunt.PULL_R}
{TI if vendor else COMPARATOR}
"""


def ramp(vendor=False):
    # Slow enough to distinguish static thresholds from the filter lag.
    return Deck(
        "ramp_ti" if vendor else "ramp",
        f"""
{".include tlv1805.lib" if vendor else ""}
{MODELS}
Vbus bus 0 pwl(0 42 50u 42 5050u 50 10050u 42 10100u 42)
Vbias bias 0 12
Vsd sd 0 0
Vref ref 0 2.5
{sense(shunt.FILTER_PF, vendor)}
Cgate gate 0 6.1n
""",
        "v(bus) v(vs) v(out) v(gate) i(vbias)",
        10.1e-3,
        0.25e-6,
    )


def channel(p):
    # A high-impedance OUT when SD is high leaves only R108 pulling G low.
    # TPS3700 B: delay rail qualification by an estimated 29 us, and allow
    # 450 us from 1.8 V after a true cold start. U102 current is not ideal
    # until R103 can source both the reference and the SHDN pull-up.
    r = values(p.corner)
    feed = shunt.BIAS_R / 2
    dump = 1e9 if p.fault == "rd_open" else p.rd
    lrd = 0.1 + length("RD4") * p.loop_uh_m
    return f"""
R101 bus b_mid {feed:g}
R102 b_mid bias {feed:g}
Cbias bias 0 {p.bias_uf}u
Bz bias 0 i=max(0,v(bias)-{13.28 if p.corner == "low" else 11.9})/20
Bmonitor bias 0 i=13u*tanh(v(bias))
R103 bus ref {shunt.REF_R}
Bref ref 0 i=max(0,v(ref)-{r["ref"] + r["offset"]})/1
R109 bias uv {shunt.UV_R}
R110 uv 0 {shunt.UV_LOW_R}
R111 ref sd {shunt.SHDN_R}
Suv high valid uv 0 sw_uv
Rleak valid 0 1k
Rwait valid ok 1meg
Cwait ok 0 42p
Bpor current 0 v=0.5+0.5*tanh((v(bias)-1.8)*100)
Rpor current startup 1meg
Cpor startup 0 649p
Bsd good 0 v=min(v(startup),v(ok))
Ssd sd 0 good 0 sw_en
{sense(p.c_filter_pf, p.vendor, p.corner)}
R112 bus 0 10k
* Capacitor loss and inductance, including the local MLCC in parallel.
Rcap bus el {p.esr}
Lcap el store 12n
C106 store 0 {p.cap}m
Rmlcc bus bypass 0.01
C104 bypass 0 1u
Rds sw drain 0.001
M101 drain gate 0 0 ch
Cgs gate 0 4.5n
Cgd gate sw 260p
Cds sw 0 787p
Dbody 0 sw fw
D101 sw bus fw
Lrd bus lead {lrd}u
Rwire lead lug 0.02
Rdump lug sw {dump}
"""


def brake_guesses(name):
    for node, value in {
        "store": 42,
        "bypass": 42,
        "sw": 42,
        "drain": 42,
        "lead": 42,
        "lug": 42,
        "bias": 12.1,
        "ref": 2.5,
        "vs": 2.3,
        "sd": 0,
        "uv": 0.45,
        "gate": 0,
        "out": 0,
        "startup": 1,
        "ok": 1,
        "good": 1,
    }.items():
        yield f".nodeset v({name}.{node})={value}"


def nodeset(p):
    # Keep ngspice from falling back to a partially charged transient
    # operating point with internal feedback. These are guesses only.
    if not p.initial:
        return ""
    result = [".nodeset v(bus)=42 v(kfe)=42 v(drive)=42"]
    for j in [4, 1, 2, 3] if p.intact == 4 else [4]:
        if p.branches:
            result.append(f".nodeset v(main)=42 v(leg{j})=42 v(bank{j})=42")
            if j != 4 and p.branches != 4:
                continue
            result.append(f".nodeset v(wire{j})=42")
        if j != 4:
            result.append(f".nodeset v(x{j})=42")
        result.extend(brake_guesses(f"x{j}"))
    return "\n".join(result)


def feeds(p):
    lines = []
    for j in range(p.intact):
        n = (4, 1, 2, 3)[j]
        route = length(f"feed_M{n}") + length(f"feed_M{n}_top")
        leg = "bus" if j == 0 else f"x{n}"
        lines.append(f"""
Rf{n} main leg{n} 0.0119
Rcan{n} leg{n} bank{n} 0.018
Cbank{n} bank{n} 0 {0.8 * shunt.PWR_MF}m
Rbleed{n} leg{n} 0 10k
""")
        if j >= p.branches:
            continue
        lines.append(f"""
Rfeed{n} leg{n} wire{n} {0.012 + route * 0.027}
Lfeed{n} wire{n} {leg} {route * p.loop_uh_m}u
""")
        if j:
            lines.append(
                f"X{n} {leg} high {'other' if p.fault == 'rd_open' else 'brake'}\n"
            )
    return "".join(lines)


def motor_cap(p, drive, suffix):
    return f"""Rdrive{suffix} {drive} drive{suffix} 0.015
Cdrive{suffix} drive{suffix} 0 {p.motor_uf}u"""


def generator(p, duration, node, suffix=""):
    return f"""Bcurrent{suffix} 0 gen{suffix} i={p.joules / duration / len(p.sources)}*v(shape)/max(30,v({node}))
Vregen{suffix} gen{suffix} {node} 0"""


def drive_path(p, duration):
    # Keep a one-motor equivalent for the original stress test. In the
    # segmented variant every motor has the same assumed terminal C.
    w1 = length("W1P_RL") + length("W1_RL")
    w2, w3 = length("W2_RL"), length("W3_RL")
    if p.injection == "lumped":
        segments = [("kfe", "bus", w1 + w2 + w3, 0.020)]
    else:
        segments = [
            ("haa", "bus", w1, 0.010),
            ("hfe", "haa", w2, 0.005),
            ("kfe", "hfe", w3, 0.005),
        ]
    probes, lines = [], []
    for drive, upstream, meters, contacts in segments:
        suffix = "" if drive == "kfe" else drive
        resistance = contacts + meters * 0.027
        if p.cut and p.cut_current == f"i(lmotor{suffix})":
            resistance = 1e9
            lines.append(f"Bstart rail {drive} i=v(rail,{drive})*(100*v(run)+1e-10)")
        lines.append(f"""
{motor_cap(p, drive, suffix)}
Rmotor{suffix} {drive} line{suffix} {resistance}
Lmotor{suffix} line{suffix} {upstream} {meters * p.loop_uh_m}u
""")
        probes.extend([f"v({drive})", f"v(drive{suffix})", f"i(lmotor{suffix})"])
    for n, node in enumerate(p.sources):
        suffix = n or ""
        lines.append(f"\n{generator(p, duration, node, suffix)}\n")
        probes.append(f"i(vregen{suffix})")
    return "\n".join(lines), " ".join(probes)


def models(p):
    return MODELS.replace("vh=7m", f"vh={values(p.corner)['hyst'] / 2}")


def excitation(p, count=1, period=0, terminal="bus"):
    duration, edge = p.ms * 1e-3, p.edge_us * 1e-6
    if count < 1 or count > 1 and period <= START + duration + edge:
        raise ValueError("overlapping return pulses")
    points = ["0 0"]
    for i in range(count):
        a = START + i * period
        b = a + duration
        points.append(f"{a} 0 {a + edge} 1 {b} 1 {b + edge} 0")
    return f"""Vinit rail 0 {p.initial}
Venable run 0 pwl(0 1 20u 1 21u 0)
Binit rail {terminal} i=v(rail,{terminal})*(100*v(run)+1e-10)
Vshape shape 0 pwl({" ".join(points)})"""


def deck(p: Regen):
    joules = p.joules
    # One triangle of ramp time on each side sums to a rectangular pulse of
    # length ms. Below 30 V the source delivers constant current instead.
    duration = p.ms * 1e-3
    edge = p.edge_us * 1e-6
    if (
        p.branches not in (0, 1, 4)
        or p.initial not in (0, V_START)
        or (p.intact != p.branches and (p.intact, p.branches) != (4, 1))
        or p.injection not in ("lumped", "haa", "hfe", "kfe", "all")
        or p.cut not in ("", "W1", "W2", "W3")
        or (p.injection == "lumped" and p.cut in ("W1", "W2"))
        or p.fault not in ("", "rd_open")
        or min(p.cap, p.rd, p.esr, p.motor_uf, p.bias_uf, p.loop_uh_m, p.step_us) <= 0
        or (p.vendor and p.corner)
        or (
            p.source_ohm is not None
            and (not p.branches or not p.initial or p.source_ohm <= 0)
        )
        or not (0 < edge < duration and joules > 0)
    ):
        raise ValueError("invalid transient")
    paths, currents = drive_path(p, duration)
    options = ""
    if p.branches == 4 and p.fault == "rd_open":
        options += f"""
.subckt other bus high
{channel(replace(p, fault=""))}
.ends other
"""
    body = f"""
{".include tlv1805.lib" if p.vendor else ""}
{models(p)}
.subckt brake bus high
{channel(p)}
.ends brake
X4 bus high brake
{feeds(p)}
{nodeset(p)}
* No pack absorption. Disconnect the initializing source before regeneration.
{excitation(p)}
{paths}
{options}
"""
    probes = (
        "v(bus) v(x4.store) v(x4.sw) v(x4.vs) v(x4.out) v(x4.ref) v(x4.bias) v(x4.sd) v(x4.gate) i(l.x4.lrd) i(l.x4.lcap) v(x4.drain) "
        + currents
    )
    if p.branches:
        probes += " v(main) v(leg4) i(lfeed4)"
    if p.source_ohm is not None:
        # Ideal reverse blocking. One-way current into the PWR1 bus only.
        body += f"""
Bforward rail source i=max(0,v(rail,main))/{p.source_ohm}
Vpack source main 0
"""
        probes += " i(vpack)"
    if p.intact == 4:
        probes += " v(leg1) v(leg2) v(leg3)"
    if p.branches == 4:
        probes += "".join(f" v(x{i}) i(l.x{i}.lrd)" for i in (1, 2, 3))
    return Deck(p.name, body, probes, duration + 0.001, p.step_us * 1e-6)


def ramp_metrics(w):
    t = w["time"]
    a, b = (edges(t, w["v(gate)"], 6, up) for up in (True, False))
    if len(a) != 1 or len(b) != 1 or a[0] >= b[0]:
        raise ValueError("ramp must have exactly one gate cycle")
    on, off = np.interp([a[0], b[0]], t, w["v(bus)"])
    return {
        "on_v": float(on),
        "off_v": float(off),
        "drive_peak_ma": float(-min(w["i(vbias)"]) * 1e3),
    }


def analyze(p, w):
    nodes = ["v(bus)", *(f"v({n})" for n in p.drives)]
    if p.branches:
        nodes.extend(["v(main)", "v(leg4)"])
    if p.intact == 4:
        nodes.extend(f"v(leg{i})" for i in (1, 2, 3))
    if p.branches == 4:
        nodes.extend(f"v(x{i})" for i in (1, 2, 3))
    start = [*nodes, "v(drive)", "v(x4.store)"]
    if "haa" in p.drives:
        start.extend(["v(drivehaa)", "v(drivehfe)"])
    before = w["time"] < START
    if any(max(abs(w[k][before] - p.initial)) > 0.03 for k in start):
        raise ValueError(f"{p.name}: inconsistent initial energy")
    if max(abs(w["v(x4.gate)"][before])) > 0.2:
        raise ValueError(f"{p.name}: unexpected initial drive")
    w, stopped = truncate(w, nodes, V_LIMIT)
    t = w["time"]
    gate, bus, kfe, rd = (
        w[v] for v in ("v(x4.gate)", "v(bus)", "v(kfe)", "i(l.x4.lrd)")
    )
    peak = max(w[v].max() for v in nodes)
    up = edges(t, gate, 6)
    energy = sum(
        np.trapezoid(w[f"i(vregen{i or ''})"] * w[f"v({node})"], t)
        for i, node in enumerate(p.sources)
    )
    if p.cut and np.max(abs(w[p.cut_current])) > 1e-6:
        raise ValueError(f"{p.name}: current across open {p.cut}")
    names = ("4", "1", "2", "3") if p.branches == 4 else ("4",)
    work = {n: np.trapezoid(w[f"i(l.x{n}.lrd)"] ** 2 * p.rd, t) for n in names}
    if p.fault == "rd_open":
        work["4"] = 0

    def switch_loss(n):
        v = w[f"v(x{n}.sw)"]
        return np.trapezoid((v - w[f"v(x{n}.drain)"]) * v / 0.001, t)

    if not stopped and p.initial and abs(energy / p.joules - 1) > 0.0005:
        raise ValueError(f"{p.name}: pulse energy mismatch")
    local = w["i(l.x4.lcap)"]
    fuses = [
        (w["v(main)"] - w[f"v(leg{i})"]) / 0.0119 for i in (4, 1, 2, 3)[: p.intact]
    ]
    after = t >= START + p.ms * 1e-3 + p.edge_us * 1e-6
    supplied = p.source_ohm is not None and not stopped
    if p.source_ohm is not None and w["i(vpack)"].min() < -1e-6:
        raise ValueError(f"{p.name}: unintended pack absorption")
    result = {
        "case": p.name,
        "status": "STOP_60V"
        if stopped
        else "OVER_55V"
        if peak > V_TARGET
        else "MODEL_ONLY",
        "bus_V": bus.max(),
        "kfe_V": kfe.max(),
        "haa_V": w["v(haa)"].max() if "haa" in p.drives else None,
        "hfe_V": w["v(hfe)"].max() if "hfe" in p.drives else None,
        "peak_node": max(nodes, key=lambda n: w[n].max()),
        "switch_V": w["v(x4.sw)"].max(),
        "rd_A": rd.max(),
        "switches": len(up),
        "min_period_us": min(np.diff(up)) * 1e6 if len(up) > 1 else None,
        "input_J": energy,
        "rd_J": work["4"],
        "all_rd_J": sum(work.values()),
        "line_A": np.max(abs(w["i(lmotor)"])),
        "harness_A": max(
            np.max(abs(w[f"i(lmotor{n.replace('kfe', '')})"])) for n in p.drives
        ),
        "cap_A2s": np.trapezoid(local**2, t),
        "main_V": w["v(main)"].max() if p.branches else None,
        "first_us": (up[0] - START) * 1e6 if len(up) else None,
        "limit_ms": (t[-1] - START) * 1e3 if stopped else None,
        "min_after_V": bus[t >= up[0]].min() if len(up) else None,
        "min_store_V": w["v(x4.store)"][t >= up[0]].min() if len(up) else None,
        "supply_peak_A": w["i(vpack)"][after].max() if supplied else None,
        "tail_A": abs(rd[t >= t[-1] - 0.1e-3]).max() if not stopped else None,
        "max_V": peak,
        "mos_J": switch_loss("4"),
        "fuse_A2s": max((np.trapezoid(i * i, t) for i in fuses), default=None),
        "fuse_peak_A": max((np.max(np.abs(i)) for i in fuses), default=None),
        "cap_loss_J": p.esr * np.trapezoid(local**2, t),
    }
    return result, w
