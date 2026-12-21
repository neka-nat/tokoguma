"""Deterministic comparison points. Sensitivities, never capabilities."""

from dataclasses import replace
from itertools import product

from .charge import C50_NF, EDGE_MS, END_MS, PI_MS, Charge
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
    # Topology comparisons only. The extra channel is absent on Rev 0.4.
    yield Regen("compare_base_bus", ms=5, extra="bus")
    yield Regen("compare_base_kfe", ms=5, extra="kfe")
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
    for uf in (4.7, 22, 47):
        yield replace(fast, name=f"compare_bus_{uf:g}", extra="bus", motor_uf=uf)
    for mm in (0, 20, 50, 100, 200, 425):
        yield replace(fast, name=f"compare_kfe_{mm}", extra="kfe", stub_mm=mm)
    for uf in (10, 47, 250):
        yield replace(
            fast, name=f"compare_cap_{uf}", extra="kfe", stub_mm=20, extra_mf=uf / 1000
        )
    for fault in ("rd_open", "extra_open"):
        yield replace(
            fast, name="compare_" + fault, extra="kfe", stub_mm=20, fault=fault
        )
    yield from local_cases(fast, ti)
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


def local_cases(fast, ti):
    """Two added 2-ohm paths with local resistors and their own bias supplies.
    'pair' splits at KFE. 'shared' sends both through the same stub.
    """
    base = Regen(
        "pair_base", ms=5, extra="pair", extra_mf=0.264, extra_esr=0.050, stub_mm=20
    )
    pair = replace(fast, extra="pair", extra_mf=0.198, extra_esr=0.100, stub_mm=20)
    yield base
    # The three nominal TI macromodels with all paths switching together
    # can collapse to a zero timestep. Compare only converged topologies.
    for label, changes in [
        ("stub", {"fault": "stub_open"}),
        ("rd", {"fault": "extra_open"}),
        ("w3", {"cut": "W3"}),
    ]:
        p = replace(base, name=f"pair_base_{label}", **changes)
        yield p
        if ti:
            yield replace(p, name=p.name + "_ti", vendor=True)
    for layout in ("pair", "shared"):
        x = replace(pair, extra=layout)
        for fault in ("", "rd_open", "extra_open"):
            yield replace(x, name=layout + "_" + (fault or "fast"), fault=fault)
        yield replace(x, name=layout + "_w3", cut="W3")
        yield replace(x, name=layout + "_low_esr", extra_mf=0.396, extra_esr=0.02)
    yield replace(pair, name="pair_stub_open", fault="stub_open")
    yield replace(pair, name="pair_w3_open_rd", cut="W3", fault="extra_open")
    yield replace(pair, name="pair_cold", initial=0)
    yield replace(pair, name="pair_cold_w3", initial=0, cut="W3")
    for m in (3, 4, 7, 10):
        yield replace(pair, name=f"pair_ms_{m}", ms=m, fault="extra_open")
    for j in (13, 14):
        yield replace(pair, name=f"pair_j_{j}", joules=j, fault="extra_open")
    for mm in (50, 100, 200):
        yield replace(pair, name=f"pair_stub_{mm}", stub_mm=mm, fault="stub_open")
    for n in (1, 4):
        yield replace(pair, name=f"pair_feeds_{n}", branches=n, fault="rd_open")
    # Match the three RL motor input capacitors. Compare the same energy
    # at each motor and split equally three ways, on an open XT4.
    for loc in ("haa", "hfe", "kfe", "all"):
        for p, label in ((fast, "bare"), (pair, "pair")):
            yield replace(p, name=f"axis_{label}_{loc}", injection=loc)
        yield replace(pair, name=f"axis_47_{loc}", injection=loc, motor_uf=47)
    yield replace(pair, name="axis_upstream_cut", injection="hfe", cut="W3")
    yield replace(pair, name="axis_isolated", injection="kfe", cut="W3")
    # Two KFE channels plus a third at HAA. Verify both islands after
    # a break and keep the full pulse on the chosen side of that break.
    spread = replace(pair, extra="spread")
    for loc, cut in product(("haa", "hfe", "kfe", "all"), ("", "W1", "W2", "W3")):
        yield replace(
            spread, name=f"spread_{loc}_{cut or 'full'}", injection=loc, cut=cut
        )
    for loc, cut in (("hfe", "W2"), ("hfe", "W3"), ("kfe", "W3")):
        yield replace(
            spread, name=f"spread_cold_{loc}_{cut}", injection=loc, cut=cut, initial=0
        )
    for mf in (0.408, 0.6):
        yield replace(pair, name=f"pair_cold_{mf}", cut="W3", initial=0, extra_mf=mf)
    # A broken W2 separates the source from both PDB1 and the HAA brake.
    # Test the terminal capacitance and whether larger branches help.
    hfe = replace(spread, injection="hfe", cut="W2")
    for uf in (1, 2.2, 10, 47):
        yield replace(hfe, name=f"spread_uf_{uf}", motor_uf=uf)
    for uf, ohm in ((492, 0.111), (720, 0.09), (960, 0.03)):
        yield replace(
            hfe, name=f"spread_cold_{uf}", initial=0, extra_mf=uf / 1000, extra_esr=ohm
        )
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

    # Two branches at different motors. Bound the individual source in
    # these comparisons, then try the full original pulse on the isolated KFE.
    split = replace(pair, extra="split", extra_mf=0.492, extra_esr=0.111)
    yield from locations(split, "split")
    for loc, cut in (("kfe", "W3"), ("all", "W1")):
        watts = 2100 if loc == "all" else 700
        yield replace(
            pair,
            name=f"split_small_{cut}",
            extra="split",
            injection=loc,
            initial=0,
            cut=cut,
            ms=1000 * PULSE_J / watts,
        )
    # Isolated after W1 opens. Charging the cold bias supply competes
    # with the motor voltage rise. Include +10 % and a deliberately
    # oversized bias capacitor. Each pair is (effective mF, ESR in ohms).
    for uf in (0.33, 0.67, 0.737, 1.2):
        for mf, r in ((0.336, 0.130), (0.408, 0.126), (0.492, 0.111)):
            if (uf, mf) == (0.67, 0.492):
                continue  # split_all_W1_0
            yield replace(
                split,
                name=f"split_bias_{round(mf * 1000)}_{round(uf * 1000)}",
                initial=0,
                injection="all",
                cut="W1",
                ms=1000 * PULSE_J / 2100,
                extra_mf=mf,
                extra_esr=r,
                bias_uf=uf,
            )
    # Two identical electrolytics per extra path. Combined effective C
    # and series loss. The parallel leg inductances also halve.
    for uf, mf, ohm in ((330, 0.396, 0.075), (390, 0.468, 0.057), (470, 0.564, 0.0555)):
        yield replace(
            split,
            name=f"split_pair_{uf}",
            initial=0,
            injection="all",
            cut="W1",
            ms=1000 * PULSE_J / 2100,
            bias_uf=0.737,
            extra_parallel=2,
            extra_mf=mf,
            extra_esr=ohm,
        )
    yield from parallel_cases(split)
    for loc, cut, watts in (("kfe", "W3", 700), ("all", "W1", 2100)):
        for uf in (1, 2.2):
            yield replace(
                split,
                name=f"split_terminal_{loc}_{uf:g}",
                initial=42,
                injection=loc,
                cut=cut,
                ms=1000 * PULSE_J / watts,
                motor_uf=uf,
                # Small input C and long trains of switching pulses need
                # smaller timesteps for integrated resistor energy.
                step_us=0.1 if loc == "kfe" else split.step_us,
            )
    yield replace(split, name="split_stress", injection="kfe", cut="W3")
    yield replace(
        split,
        name="split_open",
        injection="kfe",
        cut="W3",
        fault="extra_open",
        ms=1000 * PULSE_J / 700,
    )


def locations(p, prefix):
    """Three 700 W generators together or one alone. Open XT4."""
    positions = (
        ("haa", "W1"),
        ("hfe", "W2"),
        ("hfe", "W3"),
        ("kfe", "W3"),
        ("all", ""),
        ("all", "W1"),
        ("all", "W2"),
        ("all", "W3"),
    )
    for (loc, cut), initial in product(positions, (0, 42)):
        watts = 2100 if loc == "all" else 700
        yield replace(
            p,
            name=f"{prefix}_{loc}_{cut or 'full'}_{initial}",
            ms=1000 * PULSE_J / watts,
            injection=loc,
            cut=cut,
            initial=initial,
        )


def parallel_cases(split):
    # Bank comparisons on the two hypothetical extra brakes. At 60%
    # effective capacitance, 3x ESR and +10% bias capacitance, include
    # the individual ESLs in parallel. Keep PDB1's RD separate.
    base = replace(
        split,
        bias_uf=0.737,
        injection="all",
        initial=0,
        cut="W1",
        ms=1000 * PULSE_J / 2100,
    )

    def group(uf, n, esr):
        return replace(
            base,
            name=f"split_bank_{uf}",
            extra_mf=round(n * uf * 0.0006, 6),
            extra_esr=3 * esr / n,
            extra_parallel=n,
        )

    yield group(330, 3, 0.050)
    four = group(220, 4, 0.065)
    yield four
    # Two 4.7 ohm LTOs in parallel (+5% each) on each local board.
    # Also check the isolated knee with one resistor out, and a total
    # loss of that dump. The bias circuit and capacitor bank remain.
    bank = replace(four, parallel_rd=4.935, rd_count=2)
    yield from locations(bank, "split_220")
    for initial, uf in product((0, 42), (1, 2.2)):
        yield replace(
            bank, name=f"split_220_input_{initial}_{uf:g}", initial=initial, motor_uf=uf
        )
    knee = replace(bank, cut="W3", injection="kfe", initial=42)
    for watts in (250, 500, 600, 700):
        yield replace(
            knee,
            name=f"split_220_fault_{watts}",
            ms=1000 * PULSE_J / watts,
            fault="leg_open",
        )
    yield replace(
        knee, name="split_220_open", ms=1000 * PULSE_J / 700, fault="extra_open"
    )
    yield replace(knee, name="split_220_stress", ms=5)
    yield replace(bank, name="split_220_r_hot", parallel_rd=5.2)
    yield replace(bank, name="split_220_bias", bias_uf=0.8)
    # Four 10 ohm RD elements at +5%. Check faster bias start with
    # two 1.3 kOhm feeds (+1% for the slower start), and separate the
    # impact of this change from the parallel dump comparison.
    quad = replace(bank, parallel_rd=10.5, rd_count=4, bias_uf=0.8)
    yield replace(quad, name="split_quad_standard_feed")
    quad = replace(quad, extra_feed=2626)
    yield from locations(quad, "split_quad")
    for initial, uf in product((0, 42), (1, 2.2)):
        yield replace(
            quad,
            name=f"split_quad_input_{initial}_{uf:g}",
            initial=initial,
            motor_uf=uf,
        )
    for loc, cut, watts in (
        ("kfe", "W3", 700),
        ("all", "W1", 2100),
        ("all", "W2", 2100),
        ("all", "W3", 2100),
    ):
        for initial in (0, 42):
            yield replace(
                quad,
                name=f"split_quad_fault_{loc}_{cut}_{initial}",
                ms=1000 * PULSE_J / watts,
                injection=loc,
                cut=cut,
                initial=initial,
                fault="leg_open",
            )
    single = replace(
        quad, initial=42, injection="kfe", cut="W3", ms=1000 * PULSE_J / 700
    )
    yield replace(single, name="split_quad_hot", fault="leg_open", parallel_rd=11.1)
    yield replace(single, name="split_quad_open", fault="extra_open")
    yield replace(single, name="split_quad_stress", ms=5)
    yield replace(quad, name="split_quad_bias", bias_uf=0.9)
    yield replace(quad, name="split_quad_normal", bias_uf=0.737)
    yield replace(quad, name="split_quad_fast", extra_feed=2574)

    yield from mpt_cases(quad)


def mpt_cases(quad):
    # Use the same assumed 100 nH per element. 8.0..8.5 ohms are
    # sensitivity points around the 8.2-ohm part. Retain 3 kohm bias
    # feeds to avoid extra continuous loss if five cans suffice.
    four = replace(quad, parallel_rd=8.5)
    five = replace(
        four, extra_parallel=5, extra_mf=0.66, extra_esr=0.039, extra_feed=3000
    )
    yield from locations(five, "split_mpt")
    for model, prefix in ((four, "four"), (five, "five")):
        for fault, label in (("", "ok"), ("leg_open", "kfe"), ("hfe_open", "hfe")):
            for initial in (0, 42):
                yield replace(
                    model,
                    name=f"split_mpt_{prefix}_{label}_1u_{initial}",
                    motor_uf=1,
                    initial=initial,
                    fault=fault,
                )
    # Repeat the eight open or intact connections for each possible
    # location of a single failed resistor, retaining the nominal 4.7 uF.
    for fault, label in (("leg_open", "kfe"), ("hfe_open", "hfe")):
        yield from locations(replace(five, fault=fault), f"split_mpt_lost_{label}")
    for initial in (0, 42):
        # Swapping high ESR for lower ESR changes the switching waveform.
        for fault, label in (("", "ok"), ("leg_open", "kfe"), ("hfe_open", "hfe")):
            yield replace(
                five,
                name=f"split_mpt_esr_{label}_{initial}",
                extra_esr=0.0065,
                fault=fault,
                initial=initial,
                motor_uf=1,
            )
    # Voltage at HAA spikes at the end of the pulse. Compare an
    # independent 2.2 uF bypass at -10% with wiring loss and lead ESL.
    for initial, (fault, label) in product(
        (0, 42), (("", "ok"), ("leg_open", "kfe"), ("hfe_open", "hfe"))
    ):
        pad = replace(
            five,
            motor_uf=1,
            haa_uf=1.98,
            extra_esr=0.0065,
            initial=initial,
            fault=fault,
        )
        for nh in (5, 10, 40):
            yield replace(pad, name=f"split_pad_{label}_{initial}_{nh}", haa_nh=nh)
        for suffix, esr in (("low", 0.01), ("high", 0.1)):
            yield replace(
                pad, name=f"split_pad_{label}_{initial}_{suffix}", haa_esr=esr
            )
        yield replace(pad, name=f"split_pad_{label}_{initial}_c", haa_uf=2.42)
        yield replace(pad, name=f"split_pad_{label}_{initial}_r", extra_esr=0.039)
        yield replace(pad, name=f"split_pad_{label}_{initial}_m", motor_uf=4.7)
        if not initial:
            yield from pad_locations(pad, label)
            if fault == "hfe_open":
                yield from pad_edges(pad)
    yield replace(five, name="split_mpt_bias", bias_uf=0.9)
    yield replace(five, name="split_mpt_low_r", parallel_rd=8.0, initial=42)
    yield replace(
        five, name="split_mpt_nominal", bias_uf=0.67, parallel_rd=8.2, initial=42
    )
    knee = replace(five, initial=42, cut="W3", injection="kfe", ms=1000 * PULSE_J / 700)
    yield replace(knee, name="split_mpt_open", fault="extra_open")
    yield replace(knee, name="split_mpt_stress", ms=5)
    yield from redundant_paths(knee)


def redundant_paths(knee):
    """Keep both resistors, bias, switch, electrolytics and leads on each path."""
    # W3 already open. Duplicate the entire KFE candidate without relying
    # on the HFE circuit, or divide four resistors between two controllers.
    for initial, fault in product((0, 42), ("", "extra_open", "stub_open", "leg_open")):
        yield replace(
            knee,
            name=f"pair_mpt_{fault or 'ok'}_{initial}",
            extra="pair",
            initial=initial,
            fault=fault,
            ms=5,
        )

    # Each HFE and KFE has two banks of 3 x 220 uF (60% assumed)
    # and two 6.8 ohm MPTs per bank. Retain the HAA film capacitor.
    twin = replace(
        knee,
        extra="twin",
        extra_mf=0.396,
        extra_esr=0.065,
        extra_parallel=3,
        parallel_rd=7.0,
        rd_count=2,
        haa_uf=1.98,
    )
    for label, fault in (("ok", ""), ("kfe", "kfe_lost"), ("hfe", "hfe_lost")):
        for uf, esr in product((1, 4.7), (0.0325, 0.195)):
            c = replace(twin, motor_uf=uf, extra_esr=esr / 3, fault=fault)
            yield from locations(c, f"twin_{label}_{uf:g}_{esr * 1000:g}")

    # Isolated knee with both groups, one open element, a common
    # resistor lead open but capacitors present, or a whole branch lost.
    for initial, fault in product((0, 42), ("", "leg_open", "extra_open", "kfe_lost")):
        yield replace(
            twin,
            name=f"twin_stress_{fault or 'ok'}_{initial}",
            initial=initial,
            ms=5,
            fault=fault,
        )
    # Avoid assuming synchronous switching or exactly equal current.
    for loc, cut, watts in (("kfe", "W3", 700), ("all", "W1", 2100)):
        for initial, fault in product((0, 42), ("", "kfe_lost", "hfe_lost")):
            yield replace(
                twin,
                name=f"twin_skew_{loc}_{fault or 'ok'}_{initial}",
                injection=loc,
                cut=cut,
                ms=1000 * PULSE_J / watts,
                initial=initial,
                fault=fault,
                secondary_low=True,
                motor_uf=1,
                extra_esr=0.0325 / 3,
            )
    for initial, fault in product((0, 42), ("leg_open", "extra_open")):
        yield replace(
            twin, name=f"twin_fault_{fault}_{initial}", initial=initial, fault=fault
        )
    # The two choices below use the same number of resistors.
    for initial in (0, 42):
        yield replace(
            twin,
            name=f"twin_8r2_{initial}",
            parallel_rd=8.5,
            fault="kfe_lost",
            initial=initial,
        )
        yield replace(
            twin,
            name=f"twin_two_{initial}",
            extra_parallel=2,
            extra_mf=0.264,
            extra_esr=0.0975,
            fault="kfe_lost",
            initial=initial,
        )


def pad_locations(pad, label):
    """Use the same wiring cuts with and without the HAA capacitor.

    Three of the four combined motor/ESR choices for all axes at W1
    already exist in split_pad_* (suffix 10, r or m). Keep them unique.
    """
    for motor, esr in product((1, 4.7), (0.0065, 0.039)):
        prefix = f"split_route_{label}_{motor:g}_{esr * 1000:g}"
        model = replace(pad, motor_uf=motor, extra_esr=esr)
        for p in locations(model, prefix):
            all_w1 = p.injection == "all" and p.cut == "W1"
            if not (all_w1 and (motor == 1 or esr == 0.0065)):
                yield p
            # Complete the matched pair. The other 60 controls without
            # HAA capacitance are already present among split_mpt_*.
            if (motor == 1 and not all_w1) or (motor == 4.7 and esr == 0.0065):
                yield replace(
                    p, name=p.name.replace("split_route_", "split_plain_"), haa_uf=0
                )


def pad_edges(pad):
    """Independent stress points for the current slope and pulse integral.

    The original split_pad_hfe_0_10 supplies the 1 us comparison.
    """
    for edge in (0.1, 0.3, 0.5, 2, 10):
        yield replace(
            pad,
            name=f"split_edge_{edge:g}",
            edge_us=edge,
            step_us=0.05 if edge == 0.1 else 0.1,
        )
    for uf, esr, nh, initial in product((1.98, 2.42), (0.005, 0.1), (10, 40), (0, 42)):
        yield replace(
            pad,
            name=f"split_edge_{uf}_{esr * 1000:g}_{nh}_{initial}",
            haa_uf=uf,
            haa_esr=esr,
            haa_nh=nh,
            initial=initial,
            edge_us=0.1,
            step_us=0.1,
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
    yield from redundant_startup()


def redundant_startup():
    # Charge aggregates all local reservoirs. For a 5-can hip and
    # two n-can knee circuits, local_mf is the average of the three.
    for n, last in ((3, 21), (4, 19), (5, 17)):
        for m in (last, last + 1):
            yield Charge(
                f"cap_pair_{n}_{m}",
                mf=m + 0.00968,
                motor_a=0.216,
                local=3,
                local_mf=(5 + 2 * n) * 0.264 / 3,
            )
    for v, m in product((32, 42), (12.96, 19, 20, 22, 23)):
        yield Charge(
            f"cap_twin_{v}_{m}",
            volts=v,
            mf=m + 0.00968,
            motor_a=0.216,
            local=4,
            local_mf=0.792,
        )
    for m, r in product((20, 22, 23), (3.9, 4.3)):
        for side, factor, source in (("slow", 1.05, 0.15), ("peak", 0.95, 0.05)):
            yield Charge(
                f"cap_twin_{side}_{r}_{m}",
                mf=m + 0.00968,
                motor_a=0.216,
                local=4,
                local_mf=0.792,
                w11=r * factor,
                source_ohm=source,
            )
    # Reuse the three existing 216 mA tests at 150 mohm. Startup power
    # replaces the standby load rather than adding the two together.
    for v, r, source in product((32, 42), (4.3, 4.7), (0.15, 0.30)):
        for m in (20, 22) if (v, r, source) == (42, 4.3, 0.30) else (20,):
            for watts in (0, 10.368, 24):
                if not watts and source == 0.15 and (r == 4.7 or v == 42):
                    continue
                yield Charge(
                    f"cap_twin_load_{v}_{r}_{source}_{m}_{watts}",
                    volts=v,
                    mf=m + 0.00968,
                    local=4,
                    local_mf=0.792,
                    motor_a=0 if watts else 0.216,
                    motor_w=watts,
                    w11=r * 1.05,
                    source_ohm=source,
                )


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
    for fault in ("leg_open", "leg_short"):
        yield Charge(f"alt_load_{fault}", fault=fault, mf=12.96, parallel_load=True)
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
    # Alternatives to R11..14 only. Never replace R84 or R112..412 here.
    for r in (4700, 3300, 2700, 2200):
        for w11 in (4.465, 4.935):
            yield Charge(
                f"alt_weld_{r}_{w11}",
                volts=32,
                bleed=r,
                connected=0,
                mf=7.2,
                fault="k2_open_k3_stuck",
                w11=w11,
            )
        yield Charge(f"alt_boot_{r}", volts=36, motor_w=24, bleed=r)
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
    # The RS02 standby figure is in mA. The turn-on behaviour, including
    # any boot peak, is unknown. Also compare equal power at 48 V.
    for v, m, cap in product((32, 36, 42), (12.96, 20, 32), (0, 0.396, 0.984)):
        yield Charge(
            f"standby_{v}_{m}_{int(cap * 1000)}",
            volts=v,
            mf=m,
            local=2 if cap else 0,
            local_mf=cap,
            motor_a=0.216,
        )
        if m == 20:
            yield Charge(
                f"standby_w_{v}_{int(cap * 1000)}",
                volts=v,
                mf=m,
                local=2 if cap else 0,
                local_mf=cap,
                motor_w=10.368,
            )
    # Additional capacitance at +20 %. Find the charge-time boundary
    # and the opposing input-current cost of reducing W11.
    heavy = Charge("heavy", mf=32, motor_a=0.216, local=2, local_mf=0.984)
    for v, m in product((32, 36, 42), (25, 26, 27, 28)):
        yield replace(heavy, name=f"bound_{v}_{m}", volts=v, mf=m)
    for v, r in product((32, 36, 42), (3.6, 3.9, 4.3)):
        yield replace(heavy, name=f"bound_w11_{v}_{r}", volts=v, w11=r * 1.05)
    for v, r, sr in product((32, 42), (3.6, 3.9, 4.7), (0.05, 0.30)):
        yield replace(
            heavy, name=f"bound_low_{v}_{r}_{sr}", volts=v, w11=r * 0.95, source_ohm=sr
        )
    # Two 470 uF capacitors in parallel, at +20 % on each local brake.
    for v, m in product((32, 36, 42), (20, 24, 25, 26, 27, 28, 32)):
        yield replace(heavy, name=f"cap470_{v}_{m}", volts=v, mf=m, local_mf=1.128)
    for v, m in product((32, 36, 42), (20, 22, 23, 24, 25, 32)):
        yield replace(heavy, name=f"cap_mpt_{v}_{m}", volts=v, mf=m, local_mf=1.32)
    # Four extra HAA bypasses at +10%, on top of eight 5-can banks.
    for v, m in product((32, 42), (23, 24)):
        yield replace(
            heavy, name=f"cap_pad_{v}_{m}", volts=v, mf=m + 0.00968, local_mf=1.32
        )
    # Additional bias current in eight 2x1.3 kOhm paths (-1%).
    for v, m in product((32, 36, 42), (20, 24, 25, 26, 32)):
        yield replace(
            heavy,
            name=f"cap_quad_{v}_{m}",
            volts=v,
            mf=m,
            local_mf=1.056,
            extra_feed=2574,
        )
    for uf, n in ((330, 3), (220, 4)):
        for v, m in product((32, 42), (24, 25, 26)):
            yield replace(
                heavy,
                name=f"cap{uf}_{v}_{m}",
                volts=v,
                mf=m,
                local_mf=round(n * uf * 0.0012, 6),
            )
    for v, r, (sr, tol) in product(
        (32, 42), (3.6, 3.9, 4.3), ((0.15, 1.05), (0.05, 0.95), (0.30, 1.05))
    ):
        yield replace(
            heavy,
            name=f"cap470_w11_{v}_{r}_{sr}",
            volts=v,
            source_ohm=sr,
            w11=r * tol,
            local_mf=1.128,
        )
    # Four legs, two additional channels per leg. Include +20 %
    # capacitance, bias supplies, divider chains and bleeders.
    for v, m, watts in product((32, 36, 42), (12.96, 20, 32), (0, 12, 24)):
        yield Charge(
            f"local_boot_{v}_{m}_{watts}",
            volts=v,
            mf=m,
            local=2,
            local_mf=0.396,
            motor_w=watts,
        )
    for v, count, watts in product((32, 36, 42), (0, 2, 3), (6, 12, 15, 18, 21, 24)):
        if (watts in (12, 24) and count == 2) or (watts == 24 and count == 0):
            continue
        yield Charge(
            f"budget_{v}_{count}_{watts}",
            volts=v,
            local=count,
            local_mf=0.396 if count else 0,
            motor_w=watts,
        )
    for v, r in product((32, 36, 42), (3.6, 3.9)):
        yield Charge(
            f"local_w11_{v}_{r}",
            volts=v,
            local=2,
            local_mf=0.396,
            w11=r * 1.05,
            motor_w=24,
        )


def pack_cases():
    for c, i in product((0.1, 1, 10, 100), (0, 1, 3, 4)):
        yield Loss(
            f"loss_{c:g}_{i}", total_uf=c, leak_ma=i, open_ms=c * 10, step_us=min(c, 10)
        )
    yield Loss("brief", total_uf=0.1, open_ms=0.25, step_us=0.1)
    yield Loss("long", total_uf=10, open_ms=300, leak_ma=3)
    for r in (4700, 3300):
        yield Loss(f"bleed_{r}", total_uf=10, leak_ma=3, open_ms=100, bleed=r)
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


def route_pairs(transients):
    """Match the fixed HAA network to a control with only the bypass removed."""
    plain = {replace(p, name=""): p.name for p in transients if not p.haa_uf}
    return {
        p.name: plain[replace(p, name="", haa_uf=0)]
        for p in transients
        if p.extra == "split"
        and (p.haa_uf, p.haa_esr, p.haa_nh, p.edge_us) == (1.98, 0.020, 10, 1)
    }


ROUTES = route_pairs(list(regen_cases()))
CHECKS = (
    {
        "cap_mpt_42_22",
        "cap_mpt_42_23",
        "cap_mpt_42_24",
        "cap_quad_42_25",
        "cap_quad_42_26",
        "cap220_42_25",
        "cap220_42_26",
        "cap330_42_24",
        "cap330_42_25",
        "cap470_42_25",
        "cap470_42_26",
        "cap470_42_32",
        "coss_start_200",
        "coss_start_3200",
        "coss_open_200",
        "coss_open_3200",
        "mid_ok_32_1",
        "mid_open_32_-1",
        "mid_late_32_-1",
        "mid_late_42_1",
        "mid_left_1321",
        "mid_right_1321",
        "mid_left_1335",
        "mid_right_1335",
        "mid_left_1337",
        "mid_right_1337",
        "mid_left_edge_2",
        "mid_right_edge_2",
        "mid_left_edge_5",
        "mid_right_edge_5",
        "late_1335",
        "late_1337",
        "feed_-1_65",
        "feed_-1_75",
        "feed_0_75",
        "late_1319",
        "late_1321",
        "mid_left_1161",
        "mid_right_1161",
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
        "bypass_late_1161",
        "bypass_end_edge_2",
        "bypass_pi_load_670_5",
        "bypass_return_55",
        "tail_0_2200",
        "tail_1_2200",
        "tail_4_2200",
        "compare_bus_4.7",
        "compare_bus_22",
        "compare_kfe_0",
        "compare_kfe_20",
        "compare_kfe_425",
        "compare_cap_47",
        "compare_rd_open",
        "compare_extra_open",
        "pair_base",
        "pair_fast",
        "shared_fast",
        "pair_rd_open",
        "pair_extra_open",
        "pair_stub_open",
        "pair_w3",
        "pair_w3_open_rd",
        "pair_cold_w3",
        "pair_j_14",
        "pair_low_esr",
        "axis_pair_haa",
        "axis_pair_hfe",
        "axis_pair_all",
        "axis_upstream_cut",
        "spread_hfe_W2",
        "spread_hfe_W3",
        "spread_haa_W1",
        "spread_kfe_W3",
        "spread_all_full",
        "spread_uf_2.2",
        "spread_cold_720",
        "work_cut_250",
        "work_all_1200",
        "work_all_1600",
        "split_all_W1_0",
        "split_kfe_W3_0",
        "split_all_W2_42",
        "split_stress",
        "split_bias_492_737",
        "split_bias_492_1200",
        "split_pair_330",
        "split_pair_390",
        "split_pair_470",
        "split_bank_330",
        "split_bank_220",
        "split_220_all_W1_0",
        "split_220_all_W1_42",
        "split_220_kfe_W3_42",
        "split_220_fault_500",
        "split_220_fault_700",
        "split_220_input_0_1",
        "split_220_bias",
        "split_220_stress",
        "split_220_fault_600",
        "split_quad_standard_feed",
        "split_quad_all_W1_0",
        "split_quad_all_W1_42",
        "split_quad_fault_kfe_W3_0",
        "split_quad_fault_kfe_W3_42",
        "split_quad_fault_all_W1_0",
        "split_quad_input_0_1",
        "split_quad_input_42_1",
        "split_mpt_open",
        "work_cut_700",
        "split_mpt_four_hfe_1u_0",
        "split_pad_hfe_0_40",
        "split_pad_hfe_0_low",
        "split_pad_hfe_0_high",
        *(p.name for p in pad_edges(Regen("seed"))),
        "cap_pad_42_23",
        "cap_pad_42_24",
        "split_mpt_bias",
        "split_mpt_stress",
        "split_quad_hot",
        "split_quad_bias",
        "split_quad_stress",
        "split_terminal_all_1",
        "split_terminal_kfe_1",
        "bound_42_26",
        "bound_42_27",
        "bound_32_28",
        "bound_w11_42_3.6",
        "bound_low_42_3.6_0.05",
        "standby_32_20_984",
        "standby_36_32_984",
        "standby_w_32_984",
        "pair_cold_0.6",
        "work_kfe_700",
        "work_all_400",
        "xt5",
        "xt10",
        "xt4_only",
        "four5",
        "lead_4.7_1",
        "filter_90_220",
        "filter_90_2200",
        "release_2200",
        "width_fast_9",
        "energy_fast_6",
        "cold_small",
        "nominal",
        "k2_32_32",
        "loaded",
        "boot_32_0.3_0",
        "boot_36_0.3_0",
        "both_32_32_0",
        "weld_0",
        "single_0",
        "healthy_36_0.11_8.64_0",
        "both_low_32_0.3_32_2",
        "return_55",
        "return_55_healthy",
        "proof_-1_32_0",
        "proof_k2_left_1",
        "proof_k2_right_1",
        "proof_rs2_open_1",
        "proof_rs2_short_1",
        "test_load_open_0",
        "late_799",
        "late_801",
        "late_1119",
        "late_1121",
        "late_1135",
        "late_1137",
        "late_1159",
        "late_1161",
        "late_1169",
        "late_1329",
        "wait_load_216_5",
        "wait_load_670_5",
        "short_edge_2",
        "short_load_670_5",
        "end_edge_2",
        "end_edge_5",
        "end_edge_4001",
        "end_load_216_5",
        "end_load_670_5",
        "end_load_670_10",
        "pi_edge_2",
        "pi_edge_5",
        "pi_edge_4001",
        "pi_load_216_5",
        "pi_load_670_5",
        "pi_load_670_10",
        "pickup_23",
        "edge_2.2_2",
        "edge_2.2_5",
        "edge_2.2_300",
        "load_edge_670_2.31_5",
        "load_edge_670_2.31_10",
        "load_edge_216_10_20",
        "notch_2.09_1",
        "notch_2.09_2",
        "notch_1_1",
        "edge_10_5",
        "edge_10_10",
        "edge_10_80",
        "edge_10_300",
        "edge_100_80",
        "test_load_open_4",
        "test_load_short_4",
        "test_leg_short_4",
        "test_leg_open_4",
        "alt_load_leg_short",
        "probe_adc_32_-2",
        "budget_36_3_12",
        "local_boot_32_20_24",
        "local_boot_42_12.96_12",
        "return_70",
        "alt_weld_2200_4.465",
        "alt_boot_2200",
        "loss_10_0",
        "loss_10_3",
        "start_stiff_1",
        "start_large_1000",
    }
    | {p.name for p in regen_cases() if p.name.startswith(("twin_", "pair_mpt_"))}
    | {p.name for p in redundant_startup()}
    | set(ROUTES)
    | set(ROUTES.values())
)


def finer(p):
    key = "step_ns" if isinstance(p, Enable) else "step_us"
    return replace(p, name=p.name + "_fine", **{key: getattr(p, key) / 2})


def matrix(ti=False):
    cases = [*regen_cases(ti), *charge_cases(), *pack_cases()]
    return cases + [finer(p) for p in cases if p.name in CHECKS]
