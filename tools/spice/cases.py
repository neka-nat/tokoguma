"""Deterministic comparison points. Sensitivities, never capabilities."""

from dataclasses import replace
from itertools import product

from .charge import C50_NF, EDGE_MS, END_MS, PI_MS, Charge
from .controller import cases as controller_cases
from .pack import Enable, Loss
from .regen import PULSE_J, Regen


def regen_cases(ti=False):
    yield Regen("xt10")
    yield Regen("xt5", ms=5)
    yield Regen("one5", ms=5, branches=1)
    yield Regen("xt4_only", ms=5, branches=1, banks=4)
    yield Regen("four5", ms=5, branches=4)
    yield Regen("four10", branches=4)
    yield Regen("rd_open", fault="rd_open")
    yield Regen("rd_one_ohm", ms=5, rd=1)
    yield Regen("cold", initial=0)
    yield Regen("cold_slow", initial=0, bias_uf=1.2)
    yield Regen("cold_small", initial=0, cap=0.25)
    # Assess other values at the same ESR and with the same pulse.
    for esr, pf in product((30, 90), (220, 1000, 2200, 4700, 10000)):
        yield Regen(f"filter_{esr}_{pf}", ms=20, esr=esr / 1000, c_filter_pf=pf)
    for pf in (220, 2200, 3300, 4700, 10000):
        yield Regen(
            f"release_{pf}",
            ms=20,
            cap=0.72,
            rd=1.9,
            corner="low",
            c_filter_pf=pf * 1.05,
        )
    yield Regen("high_ref", ms=20, corner="high", c_filter_pf=2310)
    for u in (4.7, 10, 47):
        for edge in (1, 10):
            yield Regen(f"lead_{u:g}_{edge}", motor_uf=u, edge_us=edge, loop_uh_m=2)
    # Keep pulse energy fixed while changing length, then hold length fixed.
    for variant, updates in [
        ("base", {}),
        (
            "lossy",
            {
                "rd": 2.2,
                "cap": 0.72,
                "esr": 0.09,
                "corner": "high",
                "c_filter_pf": 2310,
            },
        ),
        (
            "fast",
            {
                "rd": 2.2,
                "cap": 0.72,
                "esr": 0.09,
                "corner": "high",
                "c_filter_pf": 2310,
                "motor_uf": 4.7,
                "edge_us": 1,
                "loop_uh_m": 2,
            },
        ),
    ]:
        for ms in (5, 7, 8, 9, 10, 11, 12):
            if variant == "base" and ms in (5, 10):
                continue
            yield Regen(f"width_{variant}_{ms}", ms=ms, **updates)
        for j in (5, 5.5, 6, 6.5, 7, 7.5, 8):
            yield Regen(f"energy_{variant}_{j:g}", ms=5, joules=j, **updates)
    fast = Regen(
        "fast",
        ms=5,
        rd=2.2,
        cap=0.72,
        esr=0.09,
        corner="high",
        c_filter_pf=2310,
        motor_uf=4.7,
        edge_us=1,
        loop_uh_m=2,
    )
    # Same harness with separate HAA, HFE and KFE terminals.
    for loc in ("haa", "hfe", "kfe", "all"):
        yield replace(fast, name=f"axis_bare_{loc}", injection=loc)
    # Stress and work are intentionally varied separately. These power
    # levels are sensitivities, not motor limits or measured profiles.
    for watts in (250, 400, 700):
        for loc in ("all", "kfe"):
            yield replace(
                fast,
                name=f"work_{loc}_{watts}",
                injection=loc,
                ms=1000 * PULSE_J / watts,
            )
        yield replace(
            fast,
            name=f"work_cut_{watts}",
            injection="kfe",
            cut="W3",
            ms=1000 * PULSE_J / watts,
        )
    for watts in (1200, 1600, 2100):
        yield replace(
            fast, name=f"work_all_{watts}", injection="all", ms=1000 * PULSE_J / watts
        )
    # End the pulse near the first turn-on to expose the turn-off undershoot.
    # Compare filter values within a given harness at fixed pulse width.
    for feeds, dt in ((0, 0.2116), (1, 0.7834), (4, 2.6)):
        for pf in (220, 1000, 2200, 10000):
            yield Regen(
                f"tail_{feeds}_{pf}",
                branches=feeds,
                ms=dt,
                edge_us=10,
                cap=0.72,
                esr=0.09,
                rd=1.9,
                corner="low",
                c_filter_pf=pf * 1.05,
                joules=PULSE_J * dt / 20,
                source_ohm=0.08 if feeds else None,
            )
    if ti:
        yield Regen("xt10_ti", vendor=True)
        for pf in (220, 2200):
            yield Regen(
                f"filter_90_{pf}_ti", ms=20, esr=0.09, c_filter_pf=pf, vendor=True
            )


def charge_cases():
    for p in startup_cases():
        yield p
        # Same analog loading, disconnected U17 output. Do not change any
        # controller, current probe, polling phase or injection parameter.
        if p.late_open_ms is not None or p.name in {
            "weld_0",
            "weld_1",
            "return_50",
            "return_55",
            "return_60",
            "nominal",
        }:
            yield replace(p, name="bypass_" + p.name, guard=False)
    # Sensitivity to the assumed constant output capacitance of Q6 and Q10.
    for pf in (200, 3200):
        for base in (
            Charge("start", w11=4.7),
            Charge("loaded", motor_a=0.67),
            Charge("open", volts=32, mf=32, backfeed_ma=55, late_open_ms=END_MS + 1),
        ):
            yield replace(base, name=f"coss_{base.name}_{pf}", coss_pf=pf)
    yield from midpoint_cases()


def midpoint_cases():
    worst = Charge("mid", volts=32, mf=32, backfeed_ma=55)
    for v, c in product((32, 42), (-1, 1)):
        p = replace(
            worst, volts=v, guard_corner=c, guard_nf=2.2 - c * 0.11, clear_pf=240
        )
        yield replace(p, name=f"mid_ok_{v}_{c}")
        yield replace(p, name=f"mid_open_{v}_{c}", fault="k2_open_k3_stuck")
        yield replace(p, name=f"mid_late_{v}_{c}", late_open_ms=END_MS + 1)
    # One remaining conducting contact can feed the midpoint. Exercise
    # each pole both during the last test and after the burden is off.
    for pole, ms in product(
        ("left", "right"), (1119, 1159, 1161, 1319, 1321, 1327, 1335, 1337, 1359)
    ):
        yield replace(worst, name=f"mid_{pole}_{ms}", late_pole=pole, late_open_ms=ms)
    for pole, us in product(("left", "right"), (2, 5)):
        yield replace(
            worst,
            name=f"mid_{pole}_edge_{us}",
            late_open_ms=END_MS - us / 1000,
            late_pole=pole,
        )
    # DC leakage stress, no U14 input bias to help discharge the midpoint.
    # R85 and C51 high, late-trip comparator and driver endpoints.
    for rb, leak in product((39, 47, 100), (0, 100, 150, 200, 250, 300, 330, 400)):
        yield replace(
            worst,
            name=f"mid_leak_{rb}_{leak}",
            late_open_ms=END_MS + 1,
            guard_corner=-1,
            guard_nf=2.31,
            clear_pf=240,
            link_k=rb * 1.02,
            input_ua=0,
            link_ua=leak,
        )
    for nf, us in product((0.22, 2.2, 10), (2, 5, 10, 15, 20, 50)):
        yield replace(worst, name=f"mid_bounce_{nf}_{us}", bounce_us=us, guard_nf=nf)
    # Physical pulse transmission through Q8 and U12 is unknown. Sweep
    # the turn-off delay independently of U9's sampled feedback.
    for delay, us in product((0, 20, 100, 500), (5, 10, 25, 50, 100, 125, 300, 600)):
        if delay == 100 and us in (5, 300):  # already covered by pi_edge_*
            continue
        yield replace(
            worst,
            name=f"mid_delay_{delay}_{us}",
            feedback_us=delay,
            late_open_ms=PI_MS - us / 1000,
        )
    # Also open during the first active and inactive RDY intervals after
    # qualification. An inactive line may look like a valid edge to the Pi.
    for ms in (1367, 1373, 1382, 1393, 1422, 1471, 1482, 1532):
        yield replace(worst, name=f"mid_after_{ms}", late_open_ms=ms)


def startup_cases():
    yield Charge("nominal", w11=4.7)
    yield Charge("loaded", motor_a=0.67)
    yield Charge("loaded_min", mf=12.96, motor_a=0.67)
    yield Charge("loaded_large", mf=32, motor_a=0.67)
    yield Charge("overload", motor_a=1)
    yield Charge("weak", volts=32, source_ohm=0.30)
    yield Charge("short", fault="short")
    yield Charge("k3_open", fault="k3_open")
    yield Charge("f7_open", fault="f7_open", motor_a=0.5)
    yield Charge("contacts", contact_ohm=0.20, motor_a=0.5)
    # At 32 V the returned current can match the quiescent branch load.
    # Model the external current after precharge at a fixed absolute time.
    for current in (30, 40, 45, 50, 55, 60, 70):
        yield Charge(
            f"return_{current}", volts=32, mf=32, fault="k2_open", backfeed_ma=current
        )
    for v, r, m, bias in product(
        (32, 36, 42), (0.11, 0.30), (8.64, 10.8, 12.96, 20, 32), (-2, 0, 2)
    ):
        yield Charge(
            f"healthy_{v}_{r:g}_{m:g}_{bias}",
            volts=v,
            assist_ohm=r,
            mf=m,
            adc_error=bias,
        )
        if m != 10.8:
            yield Charge(
                f"both_low_{v}_{r:g}_{m:g}_{bias}",
                volts=v,
                assist_ohm=r,
                mf=m,
                fault="k2_open_k3_stuck",
                w11=4.465,
                adc_error=bias,
            )
    for ports in range(5):
        # No drive capacitance with all XT plugs absent. Use the maximum
        # fitted PWR1 capacitance and 1.44 mF per additional local branch.
        if ports < 4:  # four populated pairs are already in both_32_12.96_0
            yield Charge(
                f"weld_{ports}",
                fault="k2_open_k3_stuck",
                volts=32,
                connected=ports,
                mf=7.2 + ports * 1.44,
            )
        yield Charge(
            f"single_{ports}",
            fault="k2_open",
            volts=32,
            connected=ports,
            mf=7.2 + ports * 1.44,
            release=50,
            adc_error=2,
        )
    yield Charge("return_late_55", volts=32, mf=32, fault="k2_open", backfeed_ma=55, backfeed_ms=521)
    yield Charge("return_55_healthy", volts=32, mf=32, backfeed_ma=55)
    # A healthy contact can still fail a current test with another source
    # on BUS. Keep a nominal reference across the observed boundary.
    for c, ma in ((-1, 65), (-1, 75), (0, 75)):
        yield Charge(f"feed_{c}_{ma}", volts=32, mf=32, sense_corner=c, backfeed_ma=ma)
    # Check the RS2 window close to the lightest load and in the
    # external-supply case that can mask an open K2 at the voltage taps.
    for c, v, ports in product((-1, 0, 1), (32, 42), (0, 1, 4)):
        if ports == 4 and c == 0:  # already in healthy_*
            continue
        yield Charge(
            f"proof_{c}_{v}_{ports}",
            volts=v,
            connected=ports,
            mf=7.2 + ports * 1.44,
            sense_corner=c,
        )
    for c, fault in product(
        (-1, 0, 1),
        (
            "k2_left",
            "k2_right",
            "rs2_open",
            "rs2_short",
            "fb_open",
            "fb_high",
            "fb_low",
        ),
    ):
        yield Charge(
            f"proof_{fault}_{c}",
            volts=32,
            mf=32,
            fault=fault,
            backfeed_ma=55,
            sense_corner=c,
        )
    for fault, ports in product(
        ("load_open", "load_short", "leg_open", "leg_short"), (0, 4)
    ):
        yield Charge(
            f"test_{fault}_{ports}", fault=fault, connected=ports, mf=7.2 + 1.44 * ports
        )
    for ms in (
        0,
        44,
        75,
        450,
        779,
        791,
        799,
        801,
        992,
        1101,
        1119,
        1121,
        1132,
        1135,
        1137,
        1159,
        1161,
        1167,
        1169,
        1180,
        1279,
        1319,
        1321,
        1327,
        1329,
        1335,
        1337,
    ):
        yield Charge(
            f"late_{ms}",
            volts=32,
            mf=32,
            late_open_ms=ms,
            backfeed_ma=55,
        )
    # K2's contact inrush may fall entirely between RS1 conversions.
    for ms in (20, 23, 27):
        yield Charge(f"pickup_{ms}", volts=36, mf=8.64, assist_ohm=0.11, pickup=ms)
    for nf, us in product((C50_NF, 10, 100), (2, 5, 10, 80, 150, 300)):
        yield Charge(
            f"edge_{nf}_{us}",
            volts=32,
            mf=32,
            backfeed_ma=55,
            filter_nf=nf,
            late_open_ms=EDGE_MS - us / 1000,
        )
    # Worst-direction sensing errors and higher standing current
    # lengthen the filter discharge. The 2.31 nF case is C50 +5 %.
    for ma, nf, us in product((216, 670), (2.31, 4.7, 10), (5, 10, 20, 40)):
        yield Charge(
            f"load_edge_{ma}_{nf}_{us}",
            motor_a=ma / 1000,
            sense_corner=1,
            filter_nf=nf,
            late_open_ms=EDGE_MS - us / 1000,
        )
    # Compare a short dwell, the actual end of the probe, and the
    # real host qualification time. These are different sampling events.
    for label, stamp in (
        ("short", EDGE_MS + 16),
        ("end", END_MS),
        ("wait", EDGE_MS + 32),
        ("pi", PI_MS),
    ):
        for us in (2, 5, 300, 3999, 4001):
            yield Charge(
                f"{label}_edge_{us}",
                volts=32,
                mf=32,
                backfeed_ma=55,
                late_open_ms=stamp - us / 1000,
            )
        for ma, us in product((216, 670), (5, 10, 300)):
            yield Charge(
                f"{label}_load_{ma}_{us}",
                motor_a=ma / 1000,
                sense_corner=1,
                filter_nf=2.31,
                late_open_ms=stamp - us / 1000,
            )
    # Light current, weakest sensing corner. Effective -1 mV input
    # notch over the final reading, independent of the relay contacts.
    for nf, us in product((1, 2.09, 4.7, 10), (1, 2, 3, 5, 10)):
        yield Charge(
            f"notch_{nf}_{us}",
            volts=32,
            mf=7.2,
            connected=0,
            sense_corner=-1,
            filter_nf=nf,
            notch_us=us,
        )
    for v, err in product((32, 42), (-2, -1, 1, 2)):
        yield Charge(f"probe_adc_{v}_{err}", volts=v, mf=12.96, current_error=err)
    for fault, ma in product(("rs2_open", "k2_open"), (150, 185, 200, 220)):
        yield Charge(
            f"probe_{fault}_{ma}", volts=32, mf=32, fault=fault, backfeed_ma=ma
        )
    for v, m, load in product((32, 36, 42), (12.96, 20, 32), (0, 0.04, 0.67)):
        yield Charge(
            f"both_{v}_{m}_{load:g}",
            fault="k2_open_k3_stuck",
            volts=v,
            mf=m,
            motor_a=load,
        )
    for v, m in product((32, 36, 42), (12.96, 20, 32)):
        yield Charge(f"k2_{v}_{m}", volts=v, mf=m, fault="k2_open")
    for v, release, bias in product((32, 36, 42), (10, 50), (-2, 0, 2)):
        if release == 10 and bias == 0:
            continue
        yield Charge(
            f"k2_{v}_32_{release}_{bias}",
            volts=v,
            mf=32,
            fault="k2_open",
            release=release,
            adc_error=bias,
        )
    for v, r, bias in product((32, 33, 36, 42), (0.11, 0.30), (-2, 0, 2)):
        yield Charge(
            f"boot_{v}_{r:g}_{bias}", volts=v, motor_w=24, assist_ohm=r, adc_error=bias
        )
    # U9 assist inrush at low battery voltage, stiff source, small W11.
    # Compare with the lumped precharge model. Motor load here excludes
    # the separately modelled bias, discharge and monitor currents.
    for extra, ma, bias in product((0.07, 0.11), (216, 670, 750, 900, 1000), (0, 4)):
        yield Charge(
            f"assist_{extra}_{ma}_{bias}", motor_a=ma / 1000, volts=32, mf=12.96,
            w11=4.465, assist_ohm=extra, source_ohm=0.05, adc_error=bias,
            assist_tol=-1,
        )
    # The RS02 standby figure is in mA. The turn-on behaviour, including
    # any boot peak, is unknown. Also compare equal power at 48 V.
    for v, m in product((32, 36, 42), (12.96, 20, 32)):
        yield Charge(f"standby_{v}_{m}_0", volts=v, mf=m, motor_a=0.216)
        if m == 20:
            yield Charge(f"standby_w_{v}_0", volts=v, mf=m, motor_w=10.368)


def pack_cases():
    for c, i in product((0.1, 1, 10, 100), (0, 1, 3, 4)):
        yield Loss(
            f"loss_{c:g}_{i}", total_uf=c, leak_ma=i, open_ms=c * 10, step_us=min(c, 10)
        )
    yield Loss("brief", total_uf=0.1, open_ms=0.25, step_us=0.1)
    yield Loss("long", total_uf=10, open_ms=300, leak_ma=3)
    for case, r, c, a, h in [
        ("typ", 0.15, 10, 5, 0.5),
        ("stiff", 0.05, 10, 5, 2),
        ("large", 0.05, 47, 10, 2),
        ("small", 0.05, 1, 1, 0.2),
        ("damped", 0.30, 47, 10, 2),
    ]:
        for rise in (1, 10, 100, 500, 1000):
            yield Enable(f"start_{case}_{rise}", rise, r, h, c, a)
    yield Enable("start_zero_drop", rise_us=1, body_drop=0)
    # Unknown effective capacitance behind F5. C1 and C2 are secondary-side.
    for cap, rise in product((100, 220, 470), (1, 100, 1000)):
        yield Enable(f"f5_{cap}_{rise}", rise, 0.05, 0.5, cap, 10)


# Repeat selected operating points and fault boundaries at half step.
CHECKS = {
    "f5_470_1",
    "pd_normal",
    "pd_heat_15",
    "pd_heat_33",
    "pd_boot_3_2200_fast_high",
    "pd_boot_1_470_fast_low",
    "assist_0.07_900_4",
    "assist_0.11_1000_0",
    "pd_bridge",
    "pd_previous",
    "pd_step_470",
    "pd_early_470_slow",
    "pd_normal_2200_fast",
    "pd_overload",
    "pd_short",
    "pd_hotplug",
    "xt10",
    "xt5",
    "xt4_only",
    "four5",
    "cold_small",
    "filter_90_220",
    "filter_90_2200",
    "release_2200",
    "lead_4.7_1",
    "width_fast_9",
    "energy_fast_6",
    "work_cut_250",
    "work_all_400",
    "work_kfe_700",
    "work_cut_700",
    "work_all_1200",
    "work_all_1600",
    "tail_0_2200",
    "tail_1_2200",
    "tail_4_2200",
    "nominal",
    "loaded",
    "return_55",
    "return_late_55",
    "bypass_return_55",
    "return_70",
    "both_low_32_0.3_32_2",
    "healthy_36_0.11_8.64_0",
    "weld_0",
    "single_0",
    "return_55_healthy",
    "feed_-1_65",
    "feed_-1_75",
    "feed_0_75",
    "proof_-1_32_0",
    "proof_k2_left_1",
    "proof_k2_right_1",
    "proof_rs2_open_1",
    "proof_rs2_short_1",
    "test_load_open_0",
    "test_load_open_4",
    "test_load_short_4",
    "test_leg_open_4",
    "test_leg_short_4",
    "late_799",
    "late_801",
    "late_1119",
    "late_1121",
    "late_1135",
    "late_1137",
    "late_1159",
    "late_1161",
    "bypass_late_1161",
    "late_1169",
    "late_1319",
    "late_1321",
    "late_1329",
    "late_1335",
    "late_1337",
    "pickup_23",
    "edge_2.2_2",
    "edge_2.2_5",
    "edge_2.2_300",
    "edge_10_5",
    "edge_10_10",
    "edge_10_80",
    "edge_10_300",
    "edge_100_80",
    "load_edge_216_10_20",
    "load_edge_670_2.31_5",
    "load_edge_670_2.31_10",
    "short_edge_2",
    "short_load_670_5",
    "end_edge_2",
    "bypass_end_edge_2",
    "end_edge_5",
    "end_edge_4001",
    "end_load_216_5",
    "end_load_670_5",
    "end_load_670_10",
    "wait_load_216_5",
    "wait_load_670_5",
    "pi_edge_2",
    "pi_edge_5",
    "pi_edge_4001",
    "pi_load_216_5",
    "pi_load_670_5",
    "bypass_pi_load_670_5",
    "pi_load_670_10",
    "notch_1_1",
    "notch_2.09_1",
    "notch_2.09_2",
    "probe_adc_32_-2",
    "both_32_32_0",
    "k2_32_32",
    "boot_32_0.3_0",
    "boot_36_0.3_0",
    "coss_start_200",
    "coss_open_200",
    "coss_start_3200",
    "coss_open_3200",
    "mid_open_32_-1",
    "mid_late_32_-1",
    "mid_ok_32_1",
    "mid_late_42_1",
    "mid_left_1161",
    "mid_left_1321",
    "mid_left_1335",
    "mid_left_1337",
    "mid_right_1161",
    "mid_right_1321",
    "mid_right_1335",
    "mid_right_1337",
    "mid_left_edge_2",
    "mid_left_edge_5",
    "mid_right_edge_2",
    "mid_right_edge_5",
    "mid_leak_39_300",
    "mid_leak_39_330",
    "mid_leak_100_150",
    "mid_bounce_2.2_5",
    "mid_bounce_2.2_10",
    "mid_delay_0_10",
    "mid_delay_100_100",
    "mid_delay_100_125",
    "mid_after_1373",
    "mid_after_1393",
    "loss_10_0",
    "loss_10_3",
    "start_stiff_1",
    "start_large_1000",
}


def finer(p):
    key = "step_ns" if isinstance(p, Enable) else "step_us"
    return replace(p, name=p.name + "_fine", **{key: getattr(p, key) / 2})


def matrix(ti=False):
    cases = [*regen_cases(ti), *charge_cases(), *pack_cases(), *controller_cases()]
    return cases + [finer(p) for p in cases if p.name in CHECKS]
