"""Transient precharge with sampled feedback from the real host build of U9.

A replay starts just after K3 is commanded, with K1 already closed. The
returned times must reproduce the exact same relay and gate commands on
the next pass. No peripheral access. All contact delays are assumptions.
"""

import subprocess
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import numpy as np

from electronics.PWR1.firmware import host
from tokoguma.onboard import battery, power, shunt

from . import midpoint
from .engine import ROOT, Deck

FIRMWARE = ROOT / "electronics/PWR1/firmware"
TICK = 4
EDGE_MS = 1280  # sixth RDY interval ends, from K3 release
END_MS = EDGE_MS + 56
ACK_MS = END_MS + 16  # inactive interval after the final PB3 recheck
PI_MS = ACK_MS + host.CONFIRM_LOW_MS
# Include loss of the RDY train after a late trip (initial gaps up to 148 ms).
STOP_MS = 2200
# Relative to PORTB, nominal 8 MHz. simavr conversion starts minus
# 1.5 ADC clocks for sample/hold. The first PB3 read varies by code path.
SAMPLE_US = (2536, 2323, 2110, 1897)
PB3_US = 630
RECHECK_US = 0.375
# 1.5 system clocks at 8 MHz and an assumed comparator propagation
# delay. In the deck U15 is an ideal threshold plus a resistive sink.
# Shift the pin sampling only, without double counting the pull-up RC.
SYNC_US = 1.5 / 8
U15_US = 0.100
C50_NF = 2.2
C51_NF = midpoint.C51_NF
AUX_W = power.CTRL_OUT_W / power.EFF + power.AUX_W


def compile_replay(folder):
    binary = Path(folder) / "replay"
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            FIRMWARE / "supervisor.c",
            FIRMWARE / "test.c",
            "-o",
            binary,
        ],
        check=True,
        timeout=30,
    )
    subprocess.run([binary], capture_output=True, check=True, timeout=10)
    return binary


@dataclass(frozen=True)
class Charge:
    name: str
    volts: float = 42
    source_ohm: float = 0.15
    mf: float = 20
    motor_a: float = 0  # in addition to eight bleeders and the four bias supplies
    motor_w: float = 0  # alternative boot load, linear turn-on between 22 and 24 V
    backfeed_ma: float = 0  # uncommanded generation on the drive bus, from 505 ms
    connected: int = 4  # number of terminated PDB1 branches
    bleed: float = power.BLEED  # each of R11..14, independent of PDB1
    w11: float = power.PRECHARGE_R * 1.05
    assist_ohm: float = 0.30  # includes both switches, F7 and wiring
    coss_pf: float = 800  # IRF5210S, lumped across D-S, fixed sensitivity
    contact_ohm: float = 0.012  # two series contacts per relay
    bus_esr: float = 0.01
    pickup: int = 30
    release: int = 10
    fault: str = ""
    adc_error: int = 0  # signed counts on BUS
    sense_corner: int = 0  # +1: easier to pass low threshold, -1: harder
    late_open_ms: float | None = None  # relative to removal of K3 drive
    late_pole: str = "both"  # which K2 contact(s) open after pickup
    bounce_us: float = 0  # brief interruption, after the third burden pulse
    guard: bool = True  # False forces the U17 output open for comparison
    guard_corner: int = 0
    guard_nf: float = C51_NF
    clear_pf: float = 70  # unknown combined trace, sink and input capacitance
    link_k: float = 39  # R85, charged midpoint bleed
    link_ua: float = 0  # injection into the inter-pole node, not BUS
    input_ua: float = 90  # U14 bias per pin at positive common mode
    feedback_us: float = 100  # assumed time from RUN low through Q8 and U12
    local: int = 0  # hypothetical extra brakes per leg
    local_mf: float = 0  # mF per extra brake
    extra_feed: float = shunt.BIAS_R  # series feed resistance per extra brake
    parallel_load: bool = False  # rejected 4 x (2 x 470 ohm) comparison
    filter_nf: float = C50_NF
    notch_us: float = 0  # optional RS2 input disturbance, 1 mV
    current_error: int = 0  # sensitivity: RS1 counting error during probes only
    step_us: float = 100


@dataclass(frozen=True)
class Schedule:
    assist: int | None = None
    k2: int | None = None
    release: int | None = None
    trip: int | None = None
    probes: tuple[tuple[int, int], ...] = ()
    reset: float | None = None  # asynchronous RUN cutoff, independent of U9

    @property
    def off(self):
        return min(
            (at for at in (self.trip, self.reset) if at is not None), default=None
        )


def control(on, off=None):
    if on is None or (off is not None and on >= off):
        return "0"
    if on == 0 and off is None:
        return "5"
    start = "0 5" if on == 0 else f"0 0 {on}m 0 {on + 0.001}m 5"
    end = "" if off is None else f" {off}m 5 {off + 0.001}m 0"
    return f"pwl({start}{end})"


def contact(p, cmd, off, stuck):
    if stuck or cmd is None or (off is not None and cmd + p.pickup >= off):
        return "0"
    return control(cmd + p.pickup, off + p.release if off is not None else None)


def proof(p, s):
    """K2.2 to K2.3 is the only path through RS2. Even a welded K3
    cannot produce this drop. Window detector, wired open drains and
    separate burden switched by PB5 with DRV3 low. No ideal current flag.
    """
    c = p.sense_corner
    # Deliberately correlated sensitivity, not guaranteed error bounds.
    # VCC perturbation local to detector. U9 ADC reference remains 5 V.
    r = 0.004 * (1 + 0.02 * c)
    if p.fault == "rs2_open":
        r = 1e9
    elif p.fault == "rs2_short":
        r = 1e-6
    # PWR1 has a single 240 ohm path. Keep the 235 ohm alternative
    # only for comparison of single-resistor faults.
    load = (470 if p.parallel_load else 30) * (1 - c * 0.02)
    if p.parallel_load:
        paths = [
            pair
            for a in ("test_a", "test_b", "test_c", "test_e")
            for pair in (("test_bus", a), (a, "test_d"))
        ]
    else:
        chain = [
            "test_bus",
            "test_a",
            "test_b",
            "test_c",
            "test_e",
            "test_f",
            "test_h",
            "test_j",
            "test_d",
        ]
        paths = list(pairwise(chain))
    first = {"leg_open": 1e10, "leg_short": 0.001}.get(p.fault, load)
    resistors = "\n".join(
        f"R{i} {a} {b} {first if i == 98 else load}"
        for i, (a, b) in enumerate(paths, 98)
    )
    pulses = "\n".join(
        f"Vpulse{i} vtest{i} 0 {control(on, off)}"
        for i, (on, off) in enumerate(s.probes)
    )
    drive = "+".join(f"v(vtest{i})" for i in range(len(s.probes))) or "0"
    # A 1 mV negative differential disturbance at U14, not a change
    # in load. End the plateau near the last sample, with 50 ns edges.
    notch, error = "", ""
    if p.notch_us and s.release:
        end = 1000 * (s.release + EDGE_MS) - 0.8
        start = end - p.notch_us
        notch = f"Vnotch notch 0 pwl(0 0 {start - 0.05}u 0 {start}u 1m {end}u 1m {end + 0.05}u 0)"
        error = "-v(notch)"
    stuck = {"fb_low": "0", "fb_high": "5"}.get(p.fault)
    left = "0" if p.fault == "k2_left" else "1"
    right = "0" if p.fault == "k2_right" else "1"
    # Independent of current sense, the K2 inter-pole voltage can clear U7.
    # Use CMD2 before U8 so resetting RUN does not undo the veto.
    guard = midpoint.network(p, control(s.k2, s.trip))
    # U14 gain, referred output error, saturation and external filtering.
    # U15 includes a 3 mV stress per threshold, explicit R88 hysteresis.
    # Model neither overload recovery nor fast common-mode transients.
    return f"""
* Finite transitions through the 1 us control edge. Explicit reopen events only.
Eleft pole_a 0 {"stay" if p.late_pole == "right" else "c2"} 0 {left}
Eright pole_b 0 {"stay" if p.late_pole == "left" else "c2"} 0 {right}
Bkleft mid link2 i=v(mid,link2)*pole(v(pole_a))
Vs2 link2 tap 0
RS2 tap link2b {r}
Bkright link2b k2tail i=v(link2b,k2tail)*pole(v(pole_b))
R85 link2b 0 {p.link_k:g}k
* Assumed pad, trace and input capacitance, including when RS2 is open.
Cip link2 0 15p
Cim link2b 0 15p
Bip link2 0 i={p.input_ua}u*tanh(v(link2))
Bim link2b 0 i={p.input_ua}u*tanh(v(link2b))
{guard}
Vlogic logic 0 {5 - c * 0.3}
{notch}
Bu14 aim 0 v=max(0.010,min(v(logic)-0.2,{200 * (1 + c * 0.003)}*(v(link2,link2b){error})+({c * 0.024})))
* Internal first-order approximation: 398 ns small-signal, 2 V/us slew.
Bu14out 0 amp i=2m*tanh(v(aim,amp)/0.796)
Camp amp 0 1n
Eout k2_i 0 amp 0 1
R86 k2_i 0 10k
R87 k2_i k2_f 1k
C50 k2_f 0 {p.filter_nf}n
R88 k2_ok k2_f 1meg
R89 logic k2_lo {100000 * (1 + c * 0.001)}
R90 k2_lo 0 {1130 * (1 - c * 0.001)}
R91 logic k2_hi 17.8k
R92 k2_hi 0 10k
Blo low 0 v=v(k2_lo,k2_f)-({0.003 * c})
* U15B monitors the raw output. R88 only feeds the low comparator.
Bhi high 0 v=v(k2_i,k2_hi)+({0.003 * c})
.model drain sw(ron=43.75 roff=1e10 vt=0 vh=10u)
Su15a k2_ok 0 low 0 drain
Su15b k2_ok 0 high 0 drain
R93 logic k2_ok 10k
R94 k2_ok mosi {1e10 if p.fault == "fb_open" else 2200}
R95 mosi 0 47k
Cpin mosi 0 10p
{f"Vfault mosi 0 {stuck}" if stuck else ""}
{pulses}
* SCK selects Q6/Q10 only while U8 drives K3. Otherwise U16 drives Q12.
Vsck_assist assist 0 {control(s.assist, s.release)}
Bpb5 sck 0 v=max(v(assist),{drive})
Vdrv3 drv3 0 {control(0, s.release)}
Bboost boost 0 v=min(v(sck),v(drv3))
Sbuf sck test_drv 0 drv3 buffer
.model buffer sw(ron=20 roff=1e10 vt=-2.5 vh=0.05)
R96 test_drv test_g 100
R97 test_g 0 47k
Cgate test_g 0 300p
Sq12 test_d 0 test_g 0 test
.model test sw(ron={1e10 if p.fault == "load_open" else 1} roff={1 if p.fault == "load_short" else 1e10} vt=3 vh=0.1)
Vtest bus test_bus 0
{resistors}
"""


def event_grid(event_ms, step_us):
    """An isolated timing source. PWL knots force ngspice breakpoints."""
    ratio = max(0.25, min(1, step_us / 100))
    # Offset by half a local step. Duplicating a PWL knot with different
    # suffixes (m vs u) creates spurious sub-femtosecond gaps in ngspice.
    times = []
    for start, end, spacing in ((0, 4, 0.025), (4, 20, 0.05), (20, 90, 0.25)):
        dt = ratio * spacing
        for t in np.arange(start + dt / 2, end, dt):
            times.append(f"{event_ms * 1000 + t:.8f}u {len(times) % 2}")
    return "Vgrid grid 0 pwl(0 0 " + " ".join(times) + ")\n"


def deck(p: Charge, s: Schedule):
    if p.fault not in (
        "",
        "k2_open",
        "k3_open",
        "f7_open",
        "short",
        "k2_open_k3_stuck",
        "k2_left",
        "k2_right",
        "rs2_open",
        "rs2_short",
        "load_open",
        "load_short",
        "leg_open",
        "leg_short",
        "fb_low",
        "fb_high",
        "fb_open",
    ):
        raise ValueError(p.fault)
    if (
        (p.motor_a and p.motor_w)
        or min(p.motor_a, p.motor_w, p.pickup, p.release) < 0
        or not p.volts > 0
        or not p.bus_esr > 0
        or not p.coss_pf > 0
        or p.assist_ohm <= 0.0322
        or not 0 <= p.connected <= 4
        or p.bleed <= 0
        or p.backfeed_ma < 0
        or not 0 <= p.notch_us < 1000
        or p.sense_corner not in (-1, 0, 1)
        or p.guard_corner not in (-1, 0, 1)
        or p.late_pole not in ("both", "left", "right")
        or (p.late_pole != "both" and p.late_open_ms is None)
        or not (0 <= p.link_ua and 0 <= p.input_ua and p.feedback_us >= 0)
        or not (p.clear_pf > 0 and p.guard_nf > 0 and p.link_k > 0)
        or p.bounce_us
        and not (1 < p.bounce_us < 1000 and p.late_open_ms is None)
        or p.local_mf < 0
        or not 0 < p.extra_feed < np.inf
        or (not p.local and p.extra_feed != shunt.BIAS_R)
        or p.local not in (0, 2, 3, 4)
        or bool(p.local_mf) != bool(p.local)
        or min(p.filter_nf, p.mf, p.w11, p.source_ohm, p.contact_ohm, p.step_us) <= 0
        or (p.late_open_ms is not None and p.late_open_ms < 0)
    ):
        raise ValueError(p.name)
    k3 = contact(
        p, 0, None if p.fault == "k2_open_k3_stuck" else s.release, p.fault == "k3_open"
    )
    stay = contact(p, s.k2, s.off, p.fault.startswith("k2_open"))
    k2 = stay
    event = None
    if (
        p.late_open_ms is not None
        and s.release
        and s.k2
        and s.release > s.k2 + p.pickup
    ):
        opening = s.release + p.late_open_ms
        if s.off is None or opening < s.off + p.release:
            k2 = control(s.k2 + p.pickup, opening)
            event = opening
    if p.bounce_us and s.k2 and s.release and s.release > s.k2 + p.pickup:
        opening = s.release + midpoint.BOUNCE_MS
        back = opening + p.bounce_us / 1000
        end = None if s.off is None else s.off + p.release
        if end is None or back + 0.001 < end:
            event = opening
            start = control(s.k2 + p.pickup, opening)
            resume = control(back, end)
            k2 = start[:-1] + resume.removeprefix("pwl(0 0")
    k1 = control(0, s.off + p.release if s.off is not None else None)
    f7_r = 0.0322
    rq = (p.assist_ohm - f7_r) / 2
    chip = power.ASSIST_CHIP_R * 1.01
    channels = p.connected * (1 + p.local)
    bias = p.connected / shunt.BIAS_R + (p.local * p.connected) / p.extra_feed
    # The two drops at R63..68 appear on the inputs of open-drain U11.
    body = f"""
.model pfet sw(ron={rq} roff=1e10 vt=4 vh=0.1)
.model pull sw(ron=1 roff=1e10 vt=2 vh=0.1)
.model veto sw(ron=20 roff=1e10 vt=0 vh=0.0005)
.model forward d(is=1n n=1.25 rs=0.05)
Vbat ocv 0 {p.volts}
Rpack ocv pack {p.source_ohm}
RQ1 pack block 0.005
Vmeter block rs 0
RS1 rs vb 0.0025
Baux vb 0 i={AUX_W}/max(15,v(vb))
Vcc vcc 0 5
Vaux aux 0 12
D3 aux bias forward
R7 bias mid 22k
R8 mid 0 22k
* One K2 pole uses half the two-pole resistance. K1 and K3 use the full pair.
.func pole(x) {{1e-10+(1+tanh((x-2.5)/0.1))/{p.contact_ohm}}}
Vrun1 c1 0 {k1}
Vrun2 c2 0 {k2}
Vstay stay 0 {stay}
Vrun3 c3 0 {k3}
Bk1 vb mid i=0.5*v(vb,mid)*pole(v(c1))
{proof(p, s)}
Vk2 k2tail bus 0
Bk3 mid pre i=0.5*v(mid,pre)*pole(v(c3))
Vw11 pre w11 0
Rw11 w11 bus {p.w11}
R60 boost en2 2200
R61 en2 0 47k
R80 en2 0 47k
R63 pre eqn 120k
R64 eqn 0 100k
R65 eqn 0 10k
R66 bus eqp 120k
R67 vcc eqp 100k
R68 eqp 0 10k
Su11 en2 0 eqn eqp veto
R57 pre pg 4700
R77 sw2 pg2 4700
R58 pg pm 2200
R59 pm pull 2200
R78 pg2 pm2 2200
R79 pm2 pull2 2200
Sq7 pull 0 en2 0 pull
Sq11 pull2 0 en2 0 pull
C42 pre pg 100n
C45 sw2 pg2 100n
Bz1 pre pg i=max(0,v(pre,pg)-12)/20
Bz2 sw2 pg2 i=max(0,v(sw2,pg2)-12)/20
Sq6 pre sw2 pre pg pfet
Sq10 sw2 boostd sw2 pg2 pfet
Dbody6 sw2 pre forward
Dbody10 boostd sw2 forward
* At turn-off the inter-FET node must retain charge. Keep both Coss
* even after K3 releases. Do not infer a Miller or nonlinear C(V) model.
Coss6 pre sw2 {p.coss_pf}p
Coss10 sw2 boostd {p.coss_pf}p
Vf7 boostd fuse 0
Rf7 fuse eqr {1e9 if p.fault == "f7_open" else f7_r}
R53 eqr bus {chip}
R54 eqr bus {chip}
R55 eqr bus {chip}
R56 eqr bus {chip}
Resr bus cap {p.bus_esr}
Cbus cap 0 {p.mf + p.local * p.connected * p.local_mf}m
Rbleeders bus 0 {1 / (4 / p.bleed + channels / power.BLEED)}
Bbias bus 0 i={bias}*max(0,v(bus)-12)+{channels}*(max(0,v(bus)-2.5)/{shunt.REF_R}+v(bus)/{shunt.RH + shunt.RL})
Bmotor bus 0 i={p.motor_a}*min(1,max(0,v(bus)/2))
Bboot bus 0 i={p.motor_w}*min(1,max(0,(v(bus)-22)/2))/max(22,v(bus))
Iexternal 0 bus pwl(0 0 505m 0 506m {p.backfeed_ma}m)
Rfault bus 0 {0.02 if p.fault == "short" else 1e10}
R20 vb s_vb 120k
R21 s_vb 0 10k
C20 s_vb 0 10n
R22 mid s_mid 120k
R23 s_mid 0 10k
C21 s_mid 0 10n
R24 bus s_bus 120k
R25 s_bus 0 10k
C22 s_bus 0 10n
Bsense isense 0 v=max(0,min(5,{power.SENSE_V_PER_A}*i(Vmeter)))
"""
    if event is not None:
        # Local breakpoints resolve PB3 near a sampling edge and the
        # slower midpoint crossing without tiny steps over all 2.2 s.
        body += event_grid(event, p.step_us)
    probes = (
        "v(pack) v(vb) v(mid) v(bus) v(cap) v(s_vb) v(s_mid) v(s_bus) v(isense) "
        "v(en2) v(pre) v(pg) v(pg2) v(sw2) v(c2) v(c3) i(vmeter) i(vw11) i(vf7) i(vk2) "
        "v(pole_a) v(pole_b) v(link2) v(link2b) i(vs2) v(k2_i) v(k2_f) v(k2_lo) v(k2_hi) v(mosi) v(test_g) "
        "v(cmd) v(cmd2) v(k2_d) v(k2_p) v(k2_n) v(clr) "
        "v(boost) v(sck) v(drv3) v(test_a) v(test_b) v(test_d) i(vtest)"
    )
    if p.notch_us and s.release:
        probes += " v(notch)"
    return Deck(p.name, body, probes, STOP_MS / 1000, p.step_us * 1e-6)


def replay(binary, p, w):
    """Use the HAL mux order, one discarded conversion per external channel.
    Approximate apertures and the two PB3 reads relative to each output tick.
    Host time before PRECHARGE is quiet, then an already established HB.
    """
    t = w["time"]
    if abs(w["v(mid)"][0] - w["v(vb)"][0]) > 0.02 or abs(w["v(bus)"][0]) > 0.05:
        raise ValueError("expected K1 closed, K3 open and BUS discharged")
    ticks = np.arange(TICK, STOP_MS + TICK, TICK)
    rows = []
    for i, node in enumerate(("s_vb", "s_mid", "s_bus", "isense")):
        sample = ticks / 1000 - SAMPLE_US[i] * 1e-6
        v = np.interp(sample, t, w[f"v({node})"])
        count = np.floor(v * 1024 / 5 + 0.5)
        if node == "s_bus":
            count += p.adc_error
        if node == "isense" and p.current_error:
            active = np.interp(sample, t, w["v(test_g)"]) >= 3
            count += active * p.current_error
        rows.append(np.clip(count, 0, 1023).astype(int))
    # Ideal latch on first crossing. This can overestimate sensitivity.
    limit = 5 * 10 / (power.LIMIT_TOP_K + 10)
    uv = battery.trip_v("UV", 0.3945, 0.6)
    ov = battery.trip_v("OV", 0.400, 0.6)
    veto = (
        (w["v(pack)"] < uv)
        | (w["v(pack)"] > ov)
        | (w["v(s_vb)"] < limit)
        | (w["v(isense)"] > limit)
    )
    clear = ticks / 1000 < (t[veto][0] if veto.any() else np.inf)
    reset = midpoint.reset_ms(p, w)
    if reset is not None:
        # PIND is read just before the first PB3 sample, not at PORTB.
        clear &= ticks - (PB3_US + SYNC_US) / 1000 < reset
    rows.append(clear.astype(int))
    # Evaluate both possible sample times. Only U9 decides whether
    # the final check is needed for this particular tick.
    early, late = (
        np.interp(ticks / 1000 - (dt + SYNC_US + U15_US) * 1e-6, t, w["v(mosi)"])
        / (5 - p.sense_corner * 0.3)
        for dt in (PB3_US, RECHECK_US)
    )

    def respond(first, last):
        samples = "".join(
            " ".join(map(str, row)) + "\n"
            for row in zip(*rows, first, last, strict=True)
        )
        return subprocess.run(
            [binary, "--replay"],
            input=samples,
            capture_output=True,
            check=True,
            text=True,
            timeout=10,
        ).stdout.splitlines()

    bits, final = (early >= 0.6).astype(int), (late >= 0.6).astype(int)
    uncertain = ((early > 0.3) & (early < 0.6)) | ((late > 0.3) & (late < 0.6))
    output = respond(bits, final)
    # Never credit an indeterminate input as proof of current. A crossing
    # outside a decision window can be harmless. Test each read separately.
    if uncertain.any():
        high, last = (early > 0.3).astype(int), (late > 0.3).astype(int)
        for a, b in ((high, final), (bits, last), (high, last)):
            if respond(a, b) != output:
                raise ValueError(
                    f"{p.name}: PB3 ambiguity changes the supervisor decision"
                )
    rows.extend((bits, final))
    tick_ms, wait_ms, window, probe_ms, edge_ms, end_ms = map(int, output[0].split())
    if (
        len(output) != len(ticks) + 1
        or tick_ms != TICK
        or not 0 < window <= min(wait_ms, 60) // TICK
        or edge_ms != EDGE_MS
        or end_ms != END_MS
        or PI_MS < end_ms + host.MAX_SAMPLE_MS
        or probe_ms != 48
        or window != 5
    ):
        raise ValueError("U9 sample cadence or count mismatch")
    relays, boost, ready, phases, faults, probe, recheck = np.array(
        [s.split() for s in output[1:]], dtype=int
    ).T
    link = host.Link()
    # Exercise the Pi filter on each reply; precondition as if begin had
    # preceded the manual reset/start sequence. No GPIO or motion.
    for ms in range(-2000, TICK, TICK):
        link.update(ms + 2000, healthy=True, begin=ms >= -1600, ready_n=True)
    # Simavr checks ready (the MCU output). The Pi sees the additional
    # hardware gate at Q8. Shift only the lost RUN edge in this screen.
    cut = None if reset is None else reset + p.feedback_us / 1000
    visible = ready if cut is None else (ready & (ticks < cut))
    ok = [
        link.update(int(ms) + 2000, healthy=True, begin=True, ready_n=not rd).bus_ready
        for ms, rd in zip(ticks, visible, strict=True)
    ]

    def first(mask):
        times = ticks[np.array(mask, dtype=bool)]
        return int(times[0]) if times.size else None

    edges = ticks[np.diff(probe, prepend=0) != 0].tolist()
    release = first((relays & 4) == 0)
    hold = (ticks >= (release or 0) + edge_ms) & (ticks < (release or 0) + end_ms)
    rel = ticks - (release or 0)
    overlap = hold & ((rel < edge_ms + 24) | (rel >= edge_ms + 40))
    if (
        len(edges) % 2
        or len(edges) > 6
        or np.any(probe & (boost | (relays != 3)))
        or np.any(probe & ready & (~overlap | (recheck == 0)))
        or np.any(
            (phases != 0) & hold & ((probe == 0) | (ready != overlap) | (recheck == 0))
        )
        or np.any(
            (phases != 0)
            & (ticks == (release or 0) + end_ms)
            & ((ready != 0) | (recheck == 0))
        )
        or np.any(recheck & (1 - np.r_[0, probe[:-1]]))
        or np.any(recheck & (1 - bits))
        or np.any(recheck & (1 - final) & (faults != 16))
    ):
        raise ValueError("unexpected PB5 probe sequence")
    s = Schedule(
        first(boost),
        first(relays & 2),
        release,
        first(phases == 0),
        tuple(zip(edges[::2], edges[1::2], strict=True)),
        round(reset, 6) if reset is not None else None,
    )
    # Recompute the signed voltage change and each current step from the ADC samples.
    gap = rows[1] - rows[2]
    response = []
    for start, end in s.probes:
        if end - start < probe_ms:
            continue
        # RS1 is evaluated at 48 ms even when the last pulse stays on.
        a, b = start // TICK, (start + probe_ms) // TICK
        response.append(rows[3][b - window : b].mean() - rows[3][a - window : a].mean())
    change = None
    closure = None
    if s.release and s.k2 and s.release == s.k2 + 60:
        i = s.k2 // TICK
        j = s.release // TICK
        closure = gap[i - window : i].mean() - gap[j - window : j].mean()
    if s.release and s.k2 and (not s.trip or s.trip >= s.release + wait_ms):
        i = s.release // TICK
        j = i + wait_ms // TICK
        change = gap[j - window : j].mean() - gap[i - window : i].mean()
    return (
        s,
        {
            "rdy_ms": first(ready),
            "rdy_cut_ms": cut,
            "pi_ms": first(ok),
            "pi_drop_ms": first(np.maximum.accumulate(ok) & ~np.array(ok)),
            "probe_end_ms": s.probes[-1][1] if s.probes else None,
            "hold_ms": end_ms - edge_ms,
            "fault_code": int(faults[-1]),
            "wait_ms": wait_ms,
            "gap_rise_counts": change,
            "gap_close_counts": closure,
            "load_min_counts": min(response, default=None),
            "load_max_counts": max(response, default=None),
        },
        {
            "ms": ticks,
            "vb": rows[0],
            "mid": rows[1],
            "bus": rows[2],
            "current": rows[3],
            "clear": rows[4],
            "k2_current": rows[5],
            "k2_final": rows[6],
            "recheck": recheck,
            "indeterminate": uncertain.astype(int),
            "probe": probe,
            "relays": relays,
            "assist": boost,
            "rdy": ready,
            "phase": phases,
            "trip": faults,
            "bus_ready": np.array(ok, dtype=int),
        },
    )


def advance(s, new):
    """Carry the first changed action forward, discard its consequences.

    A missing test pulse makes U9 trip on its first sample. Applying that
    trip at the same time would cut a good pulse short, drop K1 and alter
    the observations that are supposed to determine the trip.
    """
    if new.assist != s.assist:
        return Schedule(new.assist)
    if new.k2 != s.k2:
        return Schedule(new.assist, new.k2)
    base = Schedule(new.assist, new.k2, new.release)
    if new.release != s.release:
        return base
    for i, (start, stop) in enumerate(new.probes):
        if i == len(s.probes) or start != s.probes[i][0]:
            return Schedule(
                new.assist,
                new.k2,
                new.release,
                probes=(*new.probes[:i], (start, STOP_MS)),
            )
        if stop != s.probes[i][1] and stop != new.trip:
            return Schedule(new.assist, new.k2, new.release, probes=new.probes[: i + 1])
    return new


def polling(p, result, ticks, ready):
    """Replay the same U9 output at every integer fixed Pi period and phase.

    The Pi is an observer. Do not feed a different HB schedule back into
    the analogue run or infer contact timing from its relay commands.
    """
    if not np.array_equal(ticks, np.arange(TICK, STOP_MS + TICK, TICK)):
        raise ValueError("incomplete supervisor replay")
    release = result["release_ms"]
    opened = None if p.late_open_ms is None else release + p.late_open_ms
    for period in range(1, host.MAX_SAMPLE_MS + 1):
        for phase in range(period):
            link = host.Link()
            up = down = None
            for ms in range(phase - (2000 // period) * period, STOP_MS + 1, period):
                cut = result["rdy_cut_ms"]
                rd = (
                    ms >= TICK
                    and bool(ready[ms // TICK - 1])
                    and (cut is None or ms < cut)
                )
                status = link.update(
                    ms + 2000, healthy=True, begin=ms >= -1600, ready_n=not rd
                )
                if up is None and status.bus_ready:
                    up = ms
                elif up is not None and not status.bus_ready:
                    down = ms
                    break
            if (
                period == TICK
                and phase == 0
                and (up, down) != (result["pi_ms"], result["pi_drop_ms"])
            ):
                raise ValueError(f"{p.name}: inconsistent Pi replay")
            exposed = 0
            if opened is not None and up is not None:
                exposed = max(0, (down or STOP_MS) - max(opened, up))
            yield {
                "case": p.name,
                "period_ms": period,
                "phase_ms": phase,
                "open_ms": opened,
                "u17_enabled": p.guard,
                "pole": p.late_pole,
                "rdy_cut_ms": cut,
                "pi_ms": up,
                "pi_drop_ms": down,
                "false_ready": opened is not None and up is not None and up > opened,
                "exposed_ms": round(exposed, 6),
                "censored": exposed > 0 and down is None,
            }


def solve(engine, binary, p: Charge):
    s = Schedule()
    for n in range(1, 16):
        w = engine.run(deck(p, s))
        new, digital, traces = replay(binary, p, w)
        if new == s:
            break
        s = advance(s, new)
    else:
        raise ValueError(f"{p.name}: relay timing did not converge")
    t = w["time"]
    k2 = (w["v(pole_a)"] > 2.5) & (w["v(pole_b)"] > 2.5)
    # Sample at the start of the control ramp. The previous solver
    # point before the 50% crossing is already partially conducting.
    before = (s.k2 + p.pickup) / 1000 if k2.any() else None
    status = "TRIP" if s.trip else "MODEL_ONLY"
    if digital["pi_ms"] is not None:
        if p.fault in (
            "k2_open",
            "k2_open_k3_stuck",
            "k2_left",
            "k2_right",
            "rs2_open",
        ):
            status = "FALSE_READY"
        if p.late_open_ms is not None and s.release + p.late_open_ms < STOP_MS:
            status = (
                "FALSE_READY"
                if s.release + p.late_open_ms < digital["pi_ms"]
                else "LOST_AFTER_READY"
            )
        last = min(s.release + EDGE_MS + digital["hold_ms"], s.trip or STOP_MS)
        if (
            len(s.probes) != 3
            or s.probes[-1][1] != last
            or s.trip
            and s.trip <= last
            or digital["pi_ms"] != s.release + PI_MS
        ):
            raise ValueError(f"{p.name}: check Pi qualification timing")
        # Every check must complete before Pi qualification.
        expected = np.zeros_like(traces["ms"], dtype=bool)
        for start, end in s.probes:
            expected |= (traces["ms"] >= start + 8 * TICK) & (traces["ms"] <= end)
        if not np.array_equal(traces["recheck"], expected) or not np.all(
            traces["k2_final"][expected]
        ):
            raise ValueError(f"{p.name}: missing final current check")
    if not s.trip and digital["pi_ms"] is None:
        raise ValueError(f"{p.name}: ambiguous end state")
    # Use the actual decision windows, including the first failed
    # reading, without adding hypothetical rechecks after a trip.
    samples = []
    for on, off in s.probes:
        for ms in range(on + 8 * TICK, off + 1, TICK):
            samples.append(ms / 1000 - (PB3_US + SYNC_US + U15_US) * 1e-6)
            if traces["recheck"][ms // TICK - 1]:
                samples.append(ms / 1000 - (RECHECK_US + SYNC_US + U15_US) * 1e-6)

    def low(name):
        return np.interp(samples, t, w[name]).min() if samples else None

    result = dict(
        case=p.name,
        status=status,
        assist_ms=s.assist,
        k2_ms=s.k2,
        release_ms=s.release,
        trip_ms=s.trip,
        poll_count=None,
        poll_false=None,
        poll_max_ms=None,
        poll_censored=None,
        **digital,
        **midpoint.metrics(p, s, w, s.reset),
        total_mf=p.mf + p.connected * p.local * p.local_mf,
        min_vb_V=w["v(vb)"].min(),
        peak_A=w["i(vmeter)"].max(),
        w11_J=np.trapezoid(w["i(vw11)"] ** 2 * p.w11, t),
        f7_A2s=np.trapezoid(w["i(vf7)"] ** 2, t),
        probes=len(s.probes),
        rechecks=int(traces["recheck"].sum()),
        vetoes=int((traces["recheck"] & (1 - traces["k2_final"])).sum()),
        pb3_ambiguous=int(np.sum(traces["indeterminate"])),
        proof_A=low("i(vs2)"),
        proof_V=low("v(mosi)"),
        proof_filter_V=low("v(k2_f)"),
        test_J=np.trapezoid(w["i(vtest)"] * w["v(bus)"], t),
        test_A=w["i(vtest)"].max(),
        r99_W=np.max(
            (w["v(test_a)"] - w["v(test_d)" if p.parallel_load else "v(test_b)"]) ** 2
            / ((470 if p.parallel_load else 30) * (1 - 0.02 * p.sense_corner))
        ),
        rs2_J=np.trapezoid(w["i(vs2)"] * (w["v(link2)"] - w["v(link2b)"]), t),
        rs2_peak_V=abs(w["v(link2)"] - w["v(link2b)"]).max(),
        k2_peak_A=w["i(vk2)"].max(),
        k2_gap_V=abs(np.interp(before, t, w["v(mid)"] - w["v(bus)"]))
        if before is not None
        else None,
        passes=n,
    )
    return result, w, traces
