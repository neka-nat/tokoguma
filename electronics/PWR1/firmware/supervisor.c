/* PWR1 discrete interlock supervisor. One call per 4 ms, no asynchronous I/O. */
#include "supervisor.h"

#define TICKS(ms) ((ms) / TICK_MS)
static const Outputs blocked = { .inhibit = true };
static const Outputs idle = { 0 };

void supervisor_init(Supervisor *s) {
    *s = (Supervisor){ .phase = OFF, .last_trip = BOOT, .cooldown = TICKS(10000) };
}

static void enter(Supervisor *s, Phase phase) {
    s->phase = phase;
    s->ticks = s->pressed = s->released = s->quiet = s->equal_ticks = s->ready_tick = 0;
}

static Outputs stop(Supervisor *s, Fault reason) {
    if (s->phase != OFF) {
        s->last_trip = reason;
        if (s->phase >= VERIFY_MAIN)
            s->cooldown = TICKS(10000);
    }
    enter(s, OFF);
    return blocked;
}

static bool heartbeat(Supervisor *s, bool hb) {
    /* Qualify six consecutive intervals first. No level, first edge or
       single glitch counts as permission. A missing edge revokes it. */
    if (s->hb_age < UINT8_MAX)
        ++s->hb_age;
    if (s->hb_age > TICKS(56)) {
        s->hb_edges = 0;
        s->have_edge = false;
    }
    if (s->previous_hb != hb) {
        if (s->have_edge && s->hb_age >= TICKS(12)) {
            if (s->hb_edges < 6)
                ++s->hb_edges;
        } else {
            s->hb_edges = 0;
        }
        s->have_edge = true;
        s->previous_hb = hb;
        s->hb_age = 0;
    }
    return s->hb_edges == 6;
}

static bool within(uint16_t a, uint16_t b, uint16_t band) {
    return (a > b ? a - b : b - a) <= band;
}

static bool permit_closure(const Inputs *i) {
    return within(i->mid, i->vb, CLOSE_BAND) &&
           within(i->mid, i->bus, CLOSE_BAND) &&
           within(i->bus, i->vb, CLOSE_BAND);
}

static Outputs button(Supervisor *s, bool down, bool wrong) {
    /* Both transitions deliberate. A gap in the hold restarts it.
       Re-press during release is rejected. */
    bool arming = s->phase == WAIT_RESET;
    if (wrong || (down && (s->ticks < TICKS(160) || s->released)) ||
        (!arming && s->ticks >= TICKS(10000)))
        return stop(s, BUTTONS);
    if (down) {
        if (++s->pressed >= TICKS(2000))
            return stop(s, BUTTONS);
    } else if (s->pressed < TICKS(80)) {
        s->pressed = 0;
    } else if (++s->released >= TICKS(40)) {
        enter(s, arming ? WAIT_START : VERIFY_RUN);
        return (Outputs){ .arm_clock = arming, .run_clock = !arming };
    }
    return idle;
}

static uint16_t normalized(uint16_t raw, uint16_t bg) {
    return ((uint32_t)raw * PWR1_BG_5V + bg / 2) / bg;
}

Outputs supervisor_tick(Supervisor *s, const Inputs *raw) {
    if (s->cooldown)
        --s->cooldown;
    if (s->ticks < UINT16_MAX)
        ++s->ticks;
    if (s->phase > RUN)
        return stop(s, BAD_STATE);
    if (!heartbeat(s, raw->hb))
        return stop(s, BAD_HEARTBEAT);

    /* The 5 V regulator is not a precision ADC reference. Refer absolute
       measurements to the per-board bandgap reading first. Both NTCs are
       ratios to AVCC, and must stay in raw counts. U5 remains independent. */
    uint16_t bg = raw->bandgap;
    if ((uint32_t)bg * 47 > PWR1_BG_5V * 50U || (uint32_t)bg * 53 < PWR1_BG_5V * 50U)
        return stop(s, BAD_SUPPLY);
    Inputs scaled = *raw;
    scaled.vb = normalized(raw->vb, bg);
    scaled.mid = normalized(raw->mid, bg);
    scaled.bus = normalized(raw->bus, bg);
    scaled.stop_a = normalized(raw->stop_a, bg);
    scaled.stop_b = normalized(raw->stop_b, bg);
    scaled.current = normalized(raw->current, bg);
    const Inputs *i = &scaled;
    bool driving = s->phase >= VERIFY_MAIN;
    if (i->vb < (driving ? VB_DRIVE_MIN : VB_START_MIN) ||
        i->vb > (s->phase == RUN ? VB_RUN_MAX : VB_START_MAX))
        return stop(s, BAD_SUPPLY);
    if (i->stop_a < 418 || i->stop_a > 551 || i->stop_b < 418 || i->stop_b > 551)
        return stop(s, STOP_LOOP);
    if (i->current >= CURRENT_TRIP)  /* 14 A nominal, includes control and auxiliaries */
        return stop(s, OVERCURRENT);
    /* Require a cooler plate and board throughout the manual restart.
       A broken TS1..5 loop also clears the latch via Q9 without U9. */
    if (i->plate < (driving ? PLATE_TRIP : PLATE_REARM) || i->plate > 760 ||
        i->board < (driving ? BOARD_TRIP : BOARD_REARM) || i->board > 760)
        return stop(s, TEMPERATURE);

    if (s->phase == OFF) {
        /* Q5 pulls CLEAR_N down. Check that both flip-flops actually clear. */
        if (i->clear_n || i->armed || i->run || s->cooldown || i->reset || i->start ||
            i->mid < 56 || i->mid > 110 || i->bus > ZERO_BUS)
            return stop(s, NOT_OPEN);
        if (s->ticks < TICKS(200))
            return blocked;
        enter(s, WAIT_RESET);
        return idle;  /* Release Q5. Still no clocks and no coil commands. */
    }

    /* See the result of each clock pulse on the very next sample. */
    if (!i->clear_n || i->armed != (s->phase >= WAIT_START) ||
        i->run != (s->phase >= VERIFY_RUN))
        return stop(s, BAD_LATCH);
    if (!driving && (i->mid < 56 || i->mid > 110 || i->bus > ZERO_BUS))
        return stop(s, NOT_OPEN);
    if (s->phase >= VERIFY_RUN && (i->start || i->reset))
        return stop(s, BUTTONS);

    switch (s->phase) {
    case WAIT_RESET:
        return button(s, i->reset, i->start);
    case WAIT_START:
        return button(s, i->start, i->reset);
    case VERIFY_RUN:
        enter(s, VERIFY_MAIN);
        return (Outputs){ .relays = K1 };
    case VERIFY_MAIN:
        /* K2/K3 welded or an external source on the drive side. */
        if (i->bus > ZERO_BUS || i->mid > i->vb + 16)
            return stop(s, MAIN_CONTACT);
        if (s->ticks >= TICKS(60)) {
            if (!within(i->mid, i->vb, 16))
                return stop(s, MAIN_CONTACT);
            enter(s, PRECHARGE);
            return (Outputs){ .relays = K1 | K3 };
        }
        return (Outputs){ .relays = K1 };
    case PRECHARGE:
    case EQUALIZE:
        if (!within(i->mid, i->vb, 24) || i->bus > i->mid + CLOSE_BAND)
            return stop(s, DRIVE_VOLTAGE);
        if (s->ticks >= TICKS(CHARGE_LIMIT_MS))
            return stop(s, CHARGE_TIMEOUT);
        /* Give K3 time to pick up, then limit W11 fault energy even if
           a short keeps total input current below the current trip. */
        if ((s->ticks >= TICKS(FIRST_RISE_MS) && 5U * i->bus < i->mid) ||
            (s->ticks >= TICKS(HALF_RISE_MS) && 2U * i->bus < i->mid))
            return stop(s, SLOW_RISE);
        if (s->phase == PRECHARGE) {
            if (s->ticks >= TICKS(60) && within(i->mid, i->bus, SECOND_STAGE_BAND) &&
                within(i->vb, i->bus, SECOND_STAGE_BAND)) {
                if (++s->quiet >= TICKS(12)) {
                    /* Keep counting from K3 on. No new timeout budget. */
                    s->quiet = 0;
                    s->phase = EQUALIZE;
                }
            } else {
                s->quiet = 0;
            }
        } else {
            if (!within(i->bus, i->mid, SECOND_STAGE_BAND + 8))
                return stop(s, DRIVE_VOLTAGE);
            /* No direct Q6/Q10 feedback. A blown F7 or U11 veto must not
               leave an unloaded assist request asserted indefinitely. */
            if (++s->equal_ticks >= TICKS(ASSIST_LIMIT_MS))
                return stop(s, ASSIST_TIMEOUT);
        }
        if (s->equal_ticks >= TICKS(20) && permit_closure(i)) {
            if (++s->quiet >= TICKS(20)) {
                enter(s, OVERLAP);
                return (Outputs){ .relays = K1 | K2 | K3, .equalize = true };
            }
        } else {
            if (s->phase == EQUALIZE)
                s->quiet = 0;
        }
        return (Outputs){ .relays = K1 | K3, .equalize = (s->phase == EQUALIZE) };
    case OVERLAP:
        if (!permit_closure(i))
            return stop(s, DRIVE_VOLTAGE);
        if (s->ticks < TICKS(60))
            return (Outputs){ .relays = K1 | K2 | K3, .equalize = true };
        enter(s, RUN);
        return (Outputs){ .relays = K1 | K2 };
    case RUN:
        if (i->bus < 465 || i->bus > 842 || !within(i->mid, i->vb, 16) ||
            !within(i->mid, i->bus, 16) || !within(i->vb, i->bus, 24))
            return stop(s, DRIVE_VOLTAGE);
        /* A distinct pulse train. A parked MCU pin is never a READY.
           Qualify the bus again with K3 and the equalizer released. */
        if (s->ticks < TICKS(READY_WAIT_MS))
            return (Outputs){ .relays = K1 | K2 };
        bool on = s->ready_tick < TICKS(READY_EDGE_MS);
        if (++s->ready_tick >= 2 * TICKS(READY_EDGE_MS))
            s->ready_tick = 0;
        return (Outputs){ .relays = K1 | K2, .ready_led = on };
    default:
        return stop(s, BAD_STATE);
    }
}
