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

static void step(Bench *b) {
    b->out = supervisor_tick(&b->s, &b->in);
    Outputs o = b->out;
    assert(!(o.arm_clock && o.run_clock));
    if (o.inhibit)
        assert(!o.arm_clock && !o.run_clock && !o.relays && !o.equalize && !o.ready_led);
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
    b->elapsed += TICK_MS;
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
    assert(b.s.phase == EQUALIZE && b.out.equalize);
    if (phase == EQUALIZE) return b;
    b.in.bus = b.in.vb - CLOSE_BAND - 1;
    wait_for(&b, 40);
    assert(b.s.phase == EQUALIZE);
    b.in.bus = b.in.vb - 3;
    wait_for(&b, 20);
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
        TRIP(current, 287);
        TRIP(board, 312);
        TRIP(board, 1023);
        TRIP(plate, 209);
        TRIP(plate, 1023);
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
    wait_for(&b, CHARGE_LIMIT_MS);
    stopped(&b);
    assert(b.s.last_trip == CHARGE_TIMEOUT);
    b = reach(EQUALIZE);
    TRIP(bus, 0);
    wait_for(&b, CHARGE_LIMIT_MS - b.s.ticks * TICK_MS);
    stopped(&b);
    assert(b.s.last_trip == CHARGE_TIMEOUT);
    b = reach(EQUALIZE);
    b.in.bus = b.in.vb - CLOSE_BAND;
    wait_for(&b, 32);
    assert(b.s.phase == EQUALIZE);
    b.in.bus--;
    wait_for(&b, 4);
    b.in.bus++;
    wait_for(&b, 16);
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
    for (int n = 0; n < 12; ++n) {
        wait_for(&b, TICK_MS);
        assert(b.out.ready_led == (n % 2 == 0));
        wait_for(&b, READY_EDGE_MS - TICK_MS);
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
        b.in.board = 313;  /* ratiometric, must stay at the accepted limit */
        b.in.plate = 760;
        wait_for(&b, 11000);
        assert(b.s.phase == WAIT_RESET);
        TRIP(vb, 720 * 5000 / mv);
        TRIP(current, 290 * 5000 / mv);
        TRIP(plate, 761);
        TRIP(board, 312);
    }
}

/* Host-only bridge for the Pi test. One record per 4 ms, ideal latch
   feedback as above. No simulated data are accepted in the AVR target. */
static int exchange(void) {
    Bench b = fresh();
    unsigned hb, reset, start, closed, mid, bus;
    while (scanf("%u %u %u %u %u %u", &hb, &reset, &start, &closed, &mid, &bus) == 6) {
        b.in.hb = hb;
        b.in.reset = reset;
        b.in.start = start;
        b.in.stop_a = closed ? 501 : 0;
        b.in.mid = mid;
        b.in.bus = bus;
        step(&b);
        printf("%u %d %d\n", (unsigned)b.out.relays, b.out.equalize, !b.out.ready_led);
        fflush(stdout);
    }
    return feof(stdin) ? 0 : 1;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--exchange"))
        return exchange();
    reference();
    faults();
    panel();
    contacts();
    puts("PWR1 supervisory logic passed. Synthetic inputs only.");
    return 0;
}
