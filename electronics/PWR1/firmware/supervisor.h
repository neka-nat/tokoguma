/* PWR1 r0.5 — prototype, no hardware qualification. */
#ifndef TOKOGUMA_SUPERVISOR_H
#define TOKOGUMA_SUPERVISOR_H

#include <stdbool.h>
#include <stdint.h>

/* Ten-bit bandgap reading, with AVCC at a measured 5.000 V. The default
   is for desk calculations only. Supply a measured value per U9. */
#ifndef PWR1_BG_5V
#define PWR1_BG_5V 225
#endif
#if PWR1_BG_5V < 204 || PWR1_BG_5V > 246
#error "PWR1_BG_5V must be the ADC count for a 1.0 to 1.2 V bandgap at 5 V"
#endif

enum {
    TICK_MS = 4,
    K1 = 1, K2 = 2, K3 = 4,
    CHARGE_LIMIT_MS = 600,     /* shared by both stages, from K3 command */
    FIRST_RISE_MS = 80, HALF_RISE_MS = 160,
    ASSIST_LIMIT_MS = 100,     /* additional deadline from Q6 request */
    SECOND_STAGE_BAND = 64,     /* 4.0625 V. U11 veto near 1.2 * VCC. */
    /* VB after Q1. U13 monitors J1 independently through CLEAR_N. */
    VB_START_MIN = 489, VB_DRIVE_MIN = 473,
    VB_START_MAX = 685, VB_RUN_MAX = 842,
    CURRENT_TRIP = 358,        /* 125 mV/A, approx. 14 A at AVCC = 5 V */
    PLATE_TRIP = 265, PLATE_REARM = 320,
    BOARD_TRIP = 313, BOARD_REARM = 365,
    CLOSE_BAND = 8,            /* 8 * 65/1024 V, nominal ADC error excluded */
    READY_WAIT_MS = 800, QUALIFY_ON_MS = 36, QUALIFY_PERIOD_MS = 160,
    GAP_SAMPLES = 5, GAP_CHANGE = 2, /* MID - BUS before/after K3 release */
    PROBE_DELAY_MS = 32, PROBE_MS = 48,
    THIRD_CHECK_MS = READY_WAIT_MS + 3 * QUALIFY_PERIOD_MS, /* end of third RS1 test */
    RUN_GAP_MS = 16, RUN_ACTIVE_MS = 40,   /* inactive time limits loss detection */
    PROOF_HOLD_MS = 56,       /* 24 ms on, 16 ms off, 16 ms on with PB3 checks */
    PROOF_END_MS = THIRD_CHECK_MS + PROOF_HOLD_MS,
    PROOF_ACK_MS = PROOF_END_MS + RUN_GAP_MS, /* only after the post-test high */
    LOAD_MIN = 2, LOAD_MAX = 7, /* mean increase at RS1, 39 mA per count */
    ZERO_BUS = 23,             /* < 1.5 V nominal */
};

typedef enum {
    OFF, WAIT_RESET, WAIT_START, VERIFY_RUN, VERIFY_MAIN, PRECHARGE, EQUALIZE, OVERLAP, RUN
} Phase;

typedef enum {
    BOOT, BAD_HEARTBEAT, BAD_SUPPLY, STOP_LOOP, OVERCURRENT, TEMPERATURE,
    BAD_LATCH, BUTTONS, NOT_OPEN, MAIN_CONTACT, CHARGE_TIMEOUT, DRIVE_VOLTAGE,
    SLOW_RISE, ASSIST_TIMEOUT,
    BAD_STATE, BUS_DRIFT, K2_FEEDBACK, TEST_LOAD
} Fault;

/* Ten-bit ADC counts with AVCC reference. The HAL normalises active-low signals. */
typedef struct {
    uint16_t vb, mid, bus, current, plate, board, stop_a, stop_b, bandgap;
    bool reset, start, hb, clear_n, armed, run, k2_current;
} Inputs;

typedef struct {
    Phase phase;
    Fault last_trip;
    uint16_t ticks, cooldown;
    int16_t gap_change, load_change;
    uint16_t pressed;
    uint8_t released, quiet, equal_ticks, ready_tick, hb_age, hb_edges;
    bool previous_hb, have_edge;
} Supervisor;

typedef struct {
    uint8_t relays;
    bool inhibit, arm_clock, run_clock, equalize, probe, ready_led, recheck_current;
} Outputs;

void supervisor_init(Supervisor *s);
void supervisor_lost_current(Supervisor *s);
Outputs supervisor_tick(Supervisor *s, const Inputs *i);

#endif
