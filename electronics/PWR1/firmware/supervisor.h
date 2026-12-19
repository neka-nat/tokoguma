/* PWR1 r0.4 — prototype, no hardware qualification. */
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
    SECOND_STAGE_BAND = 72,     /* 4.57 V. U11 veto near 1.2 * VCC. */
    /* VB after Q1. U13 monitors J1 independently through CLEAR_N. */
    VB_START_MIN = 489, VB_DRIVE_MIN = 473,
    VB_START_MAX = 685, VB_RUN_MAX = 842,
    CURRENT_TRIP = 358,        /* 125 mV/A, approx. 14 A at AVCC = 5 V */
    PLATE_TRIP = 265, PLATE_REARM = 320,
    BOARD_TRIP = 313, BOARD_REARM = 365,
    CLOSE_BAND = 8,            /* 8 * 65/1024 V, nominal ADC error excluded */
    READY_WAIT_MS = 200, READY_EDGE_MS = 80,
    ZERO_BUS = 23,             /* < 1.5 V nominal */
};

typedef enum {
    OFF, WAIT_RESET, WAIT_START, VERIFY_RUN, VERIFY_MAIN, PRECHARGE, EQUALIZE, OVERLAP, RUN
} Phase;

typedef enum {
    BOOT, BAD_HEARTBEAT, BAD_SUPPLY, STOP_LOOP, OVERCURRENT, TEMPERATURE,
    BAD_LATCH, BUTTONS, NOT_OPEN, MAIN_CONTACT, CHARGE_TIMEOUT, DRIVE_VOLTAGE,
    SLOW_RISE, ASSIST_TIMEOUT,
    BAD_STATE
} Fault;

/* Ten-bit ADC counts with AVCC reference. The HAL normalises active-low signals. */
typedef struct {
    uint16_t vb, mid, bus, current, plate, board, stop_a, stop_b, bandgap;
    bool reset, start, hb, clear_n, armed, run;
} Inputs;

typedef struct {
    Phase phase;
    Fault last_trip;
    uint16_t ticks, cooldown;
    uint16_t pressed;
    uint8_t released, quiet, equal_ticks, ready_tick, hb_age, hb_edges;
    bool previous_hb, have_edge;
} Supervisor;

typedef struct {
    uint8_t relays;
    bool inhibit, arm_clock, run_clock, equalize, ready_led;
} Outputs;

void supervisor_init(Supervisor *s);
Outputs supervisor_tick(Supervisor *s, const Inputs *i);

#endif
