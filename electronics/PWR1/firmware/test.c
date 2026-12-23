/* Deterministic contact and button stimuli. No peripheral access. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "supervisor.h"

typedef struct {
    Supervisor s;
    Inputs in;
    Outputs out;
    unsigned elapsed;
} Bench;

static Bench fresh(void) {
    Bench b = { .in = {
        .vb = 567, .mid = 80, .bus = 0, .current = 24,
        .board = 512, .plate = 512, .bandgap = PWR1_BG_5V,
        .stop_a = 501, .stop_b = 501
    }};
    supervisor_init(&b.s);
    return b;
}

static bool step_with_feedback(Bench *b, bool final_current) {
    b->out = supervisor_tick(&b->s, &b->in);
    bool recheck = b->out.recheck_current;
    if (recheck && !final_current) {
        supervisor_lost_current(&b->s);
        b->out = (Outputs){ .inhibit = true };
    }
    Outputs o = b->out;
    assert(!(o.arm_clock && o.run_clock));
    if (o.inhibit)
        assert(!o.arm_clock && !o.run_clock && !o.relays && !o.equalize && !o.probe && !o.ready_led);
    if (o.probe)
        assert(b->s.phase == RUN && !o.equalize && o.relays == (K1 | K2));
    if (o.probe && o.ready_led)
        assert(recheck && b->s.ticks >= THIRD_CHECK_MS / TICK_MS && b->s.ticks < PROOF_END_MS / TICK_MS);
    if (o.ready_led)
        assert(b->s.phase == RUN && b->s.ticks >= READY_WAIT_MS / TICK_MS && o.relays == (K1 | K2));
    assert(o.equalize == (b->s.phase == EQUALIZE || b->s.phase == OVERLAP));
    if (o.equalize)
        assert((o.relays & (K1 | K3)) == (K1 | K3));
    if (o.relays) {
        assert((o.relays & K1) && !o.arm_clock && !o.run_clock);
        assert(b->in.armed && b->in.run && b->in.clear_n);
    }
    if (o.arm_clock)
        assert(b->s.phase == WAIT_START && !b->in.armed && !o.relays);
    if (o.run_clock)
        assert(b->s.phase == VERIFY_RUN && b->in.armed && !o.relays);
    /* Ideal logic for the next tick. Voltage samples are independent. */
    b->in.clear_n = !o.inhibit;
    b->in.run = !o.inhibit && (b->in.run || (o.run_clock && b->in.armed));
    b->in.armed = !o.inhibit && (b->in.armed || o.arm_clock);
    /* Synthetic inputs. Replay overwrites both, exchange uses ideal ADC. */
    b->in.k2_current = o.probe;
    if (b->s.phase == RUN)
        b->in.current = 24 + (o.probe ? 4 : 0);
    b->elapsed += TICK_MS;
    return recheck;
}

static void step(Bench *b) {
    step_with_feedback(b, b->in.k2_current);
}

static void wait_for(Bench *b, unsigned ms) {
    assert(ms % TICK_MS == 0);
    for (unsigned t = 0; t < ms; t += TICK_MS) {
        b->in.hb = (b->elapsed / 20) & 1;
        step(b);
    }
}

static void stopped(const Bench *b) {
    assert(b->s.phase == OFF && b->out.inhibit && b->out.relays == 0);
}

static void press(Bench *b, bool reset) {
    b->in.reset = reset;
    b->in.start = !reset;
    wait_for(b, 120);
    b->in.reset = b->in.start = false;
    wait_for(b, 40);
}

static Bench reach(Phase phase) {
    Bench b = fresh();
    if (phase == OFF) return b;
    wait_for(&b, 11000);
    assert(b.s.phase == WAIT_RESET && !b.out.relays);
    if (phase == WAIT_RESET) return b;
    press(&b, true);
    assert(b.s.phase == WAIT_START && b.out.arm_clock);
    wait_for(&b, 240);
    if (phase == WAIT_START) return b;
    press(&b, false);
    assert(b.s.phase == VERIFY_RUN && b.out.run_clock);
    if (phase == VERIFY_RUN) return b;
    wait_for(&b, 4);
    assert(b.s.phase == VERIFY_MAIN && b.out.relays == K1);
    if (phase == VERIFY_MAIN) return b;
    wait_for(&b, 24);
    b.in.mid = b.in.vb;
    wait_for(&b, 36);
    assert(b.s.phase == PRECHARGE && b.out.relays == (K1 | K3));
    if (phase == PRECHARGE) return b;
    wait_for(&b, 24);
    b.in.bus = b.in.vb - SECOND_STAGE_BAND - 1;
    wait_for(&b, 100);
    assert(b.s.phase == PRECHARGE && b.out.relays == (K1 | K3) && !b.out.equalize);
    b.in.bus++;
    wait_for(&b, 12);
    assert(b.s.phase == PRECHARGE && !b.out.equalize);
    wait_for(&b, TICK_MS);
    assert(b.s.phase == EQUALIZE && b.out.equalize);
    if (phase == EQUALIZE) return b;
    b.in.bus = b.in.vb - CLOSE_BAND - 1;
    wait_for(&b, 40);
    assert(b.s.phase == EQUALIZE);
    b.in.bus = b.in.vb - 3;
    wait_for(&b, 20);
    assert(b.s.phase == EQUALIZE && !(b.out.relays & K2));
    wait_for(&b, TICK_MS);
    assert(b.s.phase == OVERLAP && b.out.relays == (K1 | K2 | K3));
    if (phase == OVERLAP) return b;
    b.in.bus = b.in.vb;
    wait_for(&b, 60);
    assert(b.s.phase == RUN && b.out.relays == (K1 | K2));
    return b;
}

#define TRIP(field, value) do { \
    Bench case_ = b; \
    case_.in.field = (value); \
    step(&case_); \
    stopped(&case_); \
} while (0)

static void faults(void) {
    for (Phase p = WAIT_RESET; p <= RUN; ++p) {
        Bench b = reach(p);
        TRIP(clear_n, false);
        TRIP(armed, !b.in.armed);
        TRIP(run, !b.in.run);
        TRIP(stop_a, 0);
        TRIP(stop_b, 0);
        TRIP(stop_a, 600);
        TRIP(vb, 450);
        TRIP(vb, 863);
        TRIP(bandgap, 0);
        TRIP(bandgap, 300);
        TRIP(current, CURRENT_TRIP);
        TRIP(board, 312);
        TRIP(board, 1023);
        TRIP(plate, PLATE_TRIP - 1);
        TRIP(plate, 1023);
        if (p < OVERLAP)
            TRIP(k2_current, true);
        if (p >= VERIFY_RUN) {
            TRIP(reset, true);
            TRIP(start, true);
        }
        if (p <= VERIFY_RUN) {
            TRIP(mid, 0);
            TRIP(mid, b.in.vb);
            TRIP(bus, 24);
        }
        /* HB stuck high or low and edge chatter. */
        for (unsigned type = 0; type <= 2; ++type) {
            Bench test = b;
            if (p == VERIFY_MAIN) test.in.mid = test.in.vb;
            for (unsigned n = 0; n < 16; ++n) {
                test.in.hb = type == 2 ? n % 2 : type == 1;
                step(&test);
                if (test.out.inhibit) break;
            }
            stopped(&test);
            assert(test.s.last_trip == BAD_HEARTBEAT);
        }
    }
}

static void panel(void) {
    Bench b = fresh();
    b.in.reset = true;  /* held across boot */
    wait_for(&b, 15000);
    stopped(&b);
    b.in.reset = false;
    wait_for(&b, 1000);
    assert(b.s.phase == WAIT_RESET && !b.in.armed);
    b.in.reset = true;
    wait_for(&b, 40);
    b.in.reset = false;
    wait_for(&b, 160);
    assert(!b.in.armed);
    b.in.start = true;
    b.in.reset = true;
    step(&b);
    stopped(&b);
    b = reach(WAIT_RESET);
    b.in.reset = true;
    wait_for(&b, 3000);
    stopped(&b);
    b = reach(WAIT_RESET);
    press(&b, true);
    b.in.start = true;  /* no separation */
    step(&b);
    stopped(&b);
    b = reach(WAIT_START);
    wait_for(&b, 10000);
    assert(!b.in.armed && !b.out.relays);
    b = reach(WAIT_START);
    b.in.start = true;
    wait_for(&b, 3000);
    stopped(&b);
    b = reach(WAIT_RESET);
    press(&b, true);
    b.in.armed = false;  /* failed clock */
    step(&b);
    stopped(&b);
}

static void contacts(void) {
    Bench b = reach(VERIFY_MAIN);
    TRIP(bus, 100);
    wait_for(&b, 60);  /* no MID rise */
    stopped(&b);
    assert(b.s.last_trip == MAIN_CONTACT);
    b = reach(PRECHARGE);
    TRIP(mid, 20);
    TRIP(bus, b.in.vb + 9);
    wait_for(&b, FIRST_RISE_MS - TICK_MS);
    assert(b.s.phase == PRECHARGE);
    wait_for(&b, TICK_MS);
    stopped(&b);
    assert(b.s.last_trip == SLOW_RISE);
    b = reach(PRECHARGE);
    b.in.bus = (b.in.vb + 4) / 5;
    wait_for(&b, HALF_RISE_MS - TICK_MS);
    assert(b.s.phase == PRECHARGE);
    wait_for(&b, TICK_MS);
    stopped(&b);
    assert(b.s.last_trip == SLOW_RISE);
    b = reach(PRECHARGE);
    b.in.bus = (b.in.vb + 1) / 2;
    wait_for(&b, CHARGE_LIMIT_MS - 48);
    b.in.bus = b.in.vb - SECOND_STAGE_BAND;
    wait_for(&b, 16);
    assert(b.s.phase == EQUALIZE);
    wait_for(&b, 32);
    stopped(&b);
    assert(b.s.last_trip == CHARGE_TIMEOUT);
    b = reach(EQUALIZE);
    TRIP(bus, 0);
    wait_for(&b, ASSIST_LIMIT_MS - TICK_MS);
    assert(b.s.phase == EQUALIZE);
    wait_for(&b, TICK_MS);
    stopped(&b);
    assert(b.s.last_trip == ASSIST_TIMEOUT);
    b = reach(EQUALIZE);
    b.in.bus = b.in.vb - CLOSE_BAND;
    wait_for(&b, 32);
    assert(b.s.phase == EQUALIZE);
    b.in.bus--;
    wait_for(&b, 4);
    b.in.bus++;
    wait_for(&b, 20);
    assert(b.s.phase == EQUALIZE);
    wait_for(&b, 4);
    assert(b.s.phase == OVERLAP);
    TRIP(bus, 0);
    b = reach(RUN);
    TRIP(bus, b.in.vb - 17);
    TRIP(bus, b.in.vb + 17);
    TRIP(mid, b.in.vb - 17);
    wait_for(&b, READY_WAIT_MS - TICK_MS);
    assert(!b.out.ready_led);
    TRIP(bus, b.in.vb - CLOSE_BAND - 1);
    TRIP(mid, b.in.vb + CLOSE_BAND + 1);
    b.in.bus = b.in.vb - CLOSE_BAND;
    const unsigned widths[] = {36, 124, 36, 124, 36, 124, 24, 16, 16, 16, 40};
    for (unsigned n = 0; n < sizeof(widths) / sizeof(widths[0]); ++n) {
        wait_for(&b, TICK_MS);
        assert(b.out.ready_led == (n % 2 == 0));
        wait_for(&b, widths[n] - TICK_MS);
        assert(b.out.ready_led == (n % 2 == 0));
        TRIP(stop_a, 0);
        TRIP(bus, 0);
    }
    wait_for(&b, 400000); /* saturating timers */
    assert(b.s.phase == RUN && b.out.relays == (K1 | K2));
    b.in.stop_b = 0;
    step(&b);
    stopped(&b);
    b.in.stop_b = b.in.stop_a;
    b.in.mid = 80;
    b.in.bus = 0;
    wait_for(&b, 9000);
    stopped(&b);
    wait_for(&b, 5000);
    assert(b.s.phase == WAIT_RESET && !b.in.armed && !b.out.relays);
    press(&b, false);
    assert(!b.in.run && !b.out.relays);  /* START alone cannot resume */
}

static void reference(void) {
    /* A 42 V pack at both ends of the 5 V regulator tolerance. */
    for (int mv = 4750; mv <= 5250; mv += 500) {
        Bench b = fresh();
        b.in.bandgap = (PWR1_BG_5V * 5000u + mv / 2) / mv;
        b.in.vb = (662 * 5000 + mv / 2) / mv;
        b.in.mid = 80 * 5000 / mv;
        b.in.stop_a = b.in.stop_b = 501 * 5000 / mv;
        b.in.board = BOARD_REARM;  /* ratiometric, must stay at the accepted limit */
        b.in.plate = 760;
        wait_for(&b, 11000);
        assert(b.s.phase == WAIT_RESET);
        TRIP(vb, 720 * 5000 / mv);
        TRIP(current, 362 * 5000 / mv);
        TRIP(plate, 761);
        TRIP(board, 312);
    }
}

static void temperature(void) {
    for (int plate = 0; plate <= 1; ++plate) {
        Bench b = reach(RUN);
        uint16_t *count = plate ? &b.in.plate : &b.in.board;
        *count = plate ? PLATE_TRIP : BOARD_TRIP;
        wait_for(&b, TICK_MS);
        assert(b.s.phase == RUN);
        --*count;
        wait_for(&b, TICK_MS);
        stopped(&b);
        assert(b.s.last_trip == TEMPERATURE);
        b.in.bus = 0;
        b.in.mid = 80;
        *count = (plate ? PLATE_REARM : BOARD_REARM) - 1;
        wait_for(&b, 11000);
        stopped(&b);
        ++*count;
        wait_for(&b, 240);
        assert(b.s.phase == WAIT_RESET && !b.out.relays && !b.in.armed);
    }
}

/* Host-only bridge for the Pi test. One record per 4 ms, ideal latch
   feedback as above. No simulated data are accepted in the AVR target. */
/* Independent RC integration at 100 us and rounded ten-bit ADC samples.
   This exercises the supervisor with a delayed K3 and Q6/Q10. No claims
   about the current or the contact bounce at physical K2 closure. */
static void charging(double source, double load, bool fitted, unsigned target, Fault failure) {
    Bench b = reach(PRECHARGE);
    b.in.vb = b.in.mid = (uint16_t)(source * 1024 / 65 + 0.5);
    double bus = 0, supply = 0;
    unsigned assist = 0;
    for (unsigned ms = 0; ms < CHARGE_LIMIT_MS; ms += TICK_MS) {
        if (b.out.equalize && !assist)
            assist = ms;
        for (unsigned t = 10 * ms; t < 10 * (ms + TICK_MS); t++) {
            if (t < 300)
                continue;
            supply = (source - bus) / 4.935;
            if (fitted && assist && t >= 10 * (assist + 2))
                supply += (source - bus) / 0.67875;
            bus += (supply - load) * 0.0001 / 0.020;
        }
        b.in.bus = (uint16_t)(bus * 1024 / 65 + 0.5);
        b.in.current = (uint16_t)((supply + 51.53 / source) * 25.6 + 0.5);
        wait_for(&b, TICK_MS);
        if (b.s.phase == OVERLAP) {
            unsigned at = ms + TICK_MS;
            assert(failure == BOOT && target && assist && at >= target - 16 && at <= target + 16);
            assert(b.out.relays == (K1 | K2 | K3));
            return;
        }
        if (b.s.phase == OFF)
            break;
    }
    stopped(&b);
    assert(!target && failure != BOOT && b.s.last_trip == failure);
}

static int exchange(void) {
    Bench b = fresh();
    unsigned hb, reset, start, closed, mid, bus, sensed;
    while (scanf("%u %u %u %u %u %u %u", &hb, &reset, &start, &closed, &mid, &bus, &sensed) == 7) {
        b.in.hb = hb;
        b.in.reset = reset;
        b.in.start = start;
        b.in.stop_a = closed ? 501 : 0;
        b.in.mid = mid;
        b.in.bus = bus;
        b.in.k2_current = sensed;
        step(&b);
        printf("%u %d %d %d\n", (unsigned)b.out.relays, b.out.equalize, !b.out.ready_led, b.out.probe);
        fflush(stdout);
    }
    return feof(stdin) ? 0 : 1;
}

/* Host only. Feed ADC samples starting one tick after the K3 command.
   The circuit simulator iterates relay commands with contact delays.
   A CLEAR_N pulse between ticks also clears the two hardware latches. */
static int replay(void) {
    Bench b = reach(PRECHARGE);
    unsigned vb, mid, bus, current, clear, sensed, final_current;
    printf("%u %u %u %u %u %u\n", TICK_MS, READY_WAIT_MS, GAP_SAMPLES,
           PROBE_MS, THIRD_CHECK_MS, PROOF_END_MS);
    char line[128], tail;
    while (fgets(line, sizeof(line), stdin)) {
        /* The replay protocol is seven decimal tokens separated by spaces.
           Reject concatenated columns, signs and overly long fields. */
        if (!strchr(line, '\n') || strspn(line, "0123456789 \n") != strlen(line))
            return 1;
        for (char *p = line; *p; ++p) {
            size_t n = strspn(p, "0123456789");
            if (n > 4)
                return 1;
            p += n;
        }
        if (sscanf(line, "%u %u %u %u %u %u %u %c",
                   &vb, &mid, &bus, &current, &clear, &sensed, &final_current, &tail) != 7 ||
            vb > 1023 || mid > 1023 || bus > 1023 || current > 1023 ||
            clear > 1 || sensed > 1 || final_current > 1)
            return 1;
        b.in.vb = vb;
        b.in.mid = mid;
        b.in.bus = bus;
        b.in.current = current;
        b.in.k2_current = sensed;
        if (!clear)
            b.in.clear_n = b.in.armed = b.in.run = false;
        b.in.hb = (b.elapsed / 20) & 1;
        bool recheck = step_with_feedback(&b, final_current);
        printf("%u %d %d %u %u %d %d\n", (unsigned)b.out.relays, b.out.equalize,
               b.out.ready_led, (unsigned)b.s.phase, (unsigned)b.s.last_trip, b.out.probe, recheck);
    }
    return feof(stdin) && !ferror(stdin) ? 0 : 1;
}

static void proof(void) {
    Bench b = reach(RUN);
    for (unsigned ms = 0; ms <= THIRD_CHECK_MS + 16 * RUN_ACTIVE_MS; ms += TICK_MS) {
        assert(b.out.probe == ((ms >= 32 && ms < 80) || (ms >= 752 && ms < 800) ||
                               (ms >= 1232 && ms < 1336)));
        assert(b.s.phase == RUN);
        if (ms < READY_WAIT_MS)
            assert(!b.out.ready_led);
        else if (ms < 1280)
            assert(b.out.ready_led == ((ms - READY_WAIT_MS) % 160 < 36));
        else if (ms < 1320)
            assert(b.out.ready_led == (ms < 1304));
        else if (ms < 1352)
            assert(b.out.ready_led == (ms < 1336));
        else
            assert(b.out.ready_led == ((ms - 1352) % 56 < 40));
        unsigned next = ms + TICK_MS;
        if ((next > 60 && next <= 80) || (next > 780 && next <= 800) ||
            (next > 1260 && next <= 1336)) {
            Bench last = b;
            last.in.hb = (last.elapsed / 20) & 1;
            assert(last.in.k2_current);
            step_with_feedback(&last, false);
            stopped(&last);
            assert(last.s.last_trip == K2_FEEDBACK && last.s.cooldown == 10000 / TICK_MS);
            wait_for(&last, 4000);
            stopped(&last);
            Bench miss = b;
            miss.in.k2_current = false;
            wait_for(&miss, TICK_MS);
            stopped(&miss);
            assert(miss.s.last_trip == K2_FEEDBACK);
            miss.in.k2_current = true;
            wait_for(&miss, 4000);
            stopped(&miss);
        }
        if (ms == 32 || ms == 752 || ms == 1232) {
            for (int rise = 0; rise <= 9; ++rise) {
                Bench change = b;
                for (unsigned t = 0; t < PROBE_MS; t += TICK_MS) {
                    assert(change.out.probe);
                    change.in.current = 24 + rise;
                    wait_for(&change, TICK_MS);
                }
                if (rise < 2 || rise > 7) {
                    stopped(&change);
                    assert(change.s.last_trip == TEST_LOAD);
                } else {
                    assert(change.s.phase == RUN);
                }
            }
        }
        wait_for(&b, TICK_MS);
    }
}

static void pack_loss(void) {
    /* Regeneration holds every downstream ADC near 48 V after J1 drops.
       U13 can clear U7 between samples. Exercise both observations. */
    for (unsigned recovered = 0; recovered <= 1; ++recovered) {
        Bench b = reach(RUN);
        b.in.vb = b.in.mid = b.in.bus = 756;
        wait_for(&b, 16);
        assert(b.s.phase == RUN);
        b.in.clear_n = recovered != 0;
        b.in.armed = b.in.run = false;
        step(&b);
        stopped(&b);
        b.in.vb = 567;
        b.in.mid = 80;
        b.in.bus = 0;
        wait_for(&b, 14000);
        assert(b.s.phase == WAIT_RESET && !b.in.armed && !b.in.run && !b.out.relays);
        press(&b, false);
        assert(!b.in.run && !b.out.relays);
    }
}

static void drift(void) {
    /* A welded K3 and open K2 can hold BUS inside the closure band.
       A static channel offset alone must not look like a growing gap. */
    for (int offset = -3; offset <= 3; ++offset) {
        for (int rise = -GAP_CHANGE - 1; rise <= GAP_CHANGE + 1; ++rise) {
            Bench b = reach(OVERLAP);
            b.in.bus = b.in.mid - offset;
            wait_for(&b, 60);
            assert(b.s.phase == RUN && b.s.gap_change == -GAP_SAMPLES * offset);
            b.in.bus -= rise;
            wait_for(&b, READY_WAIT_MS - TICK_MS);
            assert(!b.out.ready_led && b.s.phase == RUN);
            wait_for(&b, TICK_MS);
            if (rise > GAP_CHANGE || rise < -GAP_CHANGE) {
                stopped(&b);
                assert(b.s.last_trip == BUS_DRIFT);
            } else {
                assert(b.s.phase == RUN && b.out.ready_led);
            }
        }
    }
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--exchange"))
        return exchange();
    if (argc == 2 && !strcmp(argv[1], "--replay"))
        return replay();
    pack_loss();
    proof();
    drift();
    reference();
    faults();
    panel();
    contacts();
    temperature();
    charging(32, 0.75, true, 548, BOOT);
    charging(36, 0.75, true, 560, BOOT);
    charging(42, 0.75, true, 576, BOOT);
    charging(42, 0.50, false, 0, ASSIST_TIMEOUT);
    charging(42, 0.75, false, 0, CHARGE_TIMEOUT);
    charging(42, 1.00, true, 0, CHARGE_TIMEOUT);
    puts("PWR1 supervisory logic passed. Synthetic inputs only.");
    return 0;
}
