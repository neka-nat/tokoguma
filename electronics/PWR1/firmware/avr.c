/* PWR1 U9, ATmega328P-AU. Internal 8 MHz RC, CKOUT disabled, BOD 4.3 V.
 * No bootloader, UART, crystal, timer ISR, PWM or direct input bypass.
 * Requires external pull resistors on the PWR1 schematic.
 */
#include <avr/io.h>
#include <avr/power.h>
#include <avr/wdt.h>
#include "supervisor.h"

#if !defined(__AVR_ATmega328P__) || F_CPU != 8000000UL
#error "Only PWR1 U9 internal 8 MHz build is defined"
#endif

static uint16_t convert(void) {
    ADCSRA |= _BV(ADSC);
    while (ADCSRA & _BV(ADSC)) {}
    return ADC;
}

static uint16_t sample(uint8_t channel) {
    ADMUX = _BV(REFS0) | channel;
    (void)convert();  /* discard after mux change */
    if (channel == 14)
        (void)convert();
    return convert();
}

static Inputs acquire(void) {
    Inputs i;
    i.vb = sample(0);
    i.mid = sample(1);
    i.bus = sample(2);
    i.current = sample(3);
    i.plate = sample(4);
    i.board = sample(5);
    i.stop_a = sample(6);
    i.stop_b = sample(7);
    i.bandgap = sample(14);
    uint8_t d = PIND;
    i.reset = !(d & _BV(PD0));
    i.start = !(d & _BV(PD1));
    i.hb = !(d & _BV(PD2));
    i.clear_n = d & _BV(PD3);
    i.armed = d & _BV(PD4);
    i.run = d & _BV(PD5);
    i.k2_current = PINB & _BV(PB3); /* MOSI input, external pull-down */
    return i;
}

static void block(void) {
    PORTD |= _BV(PD7);
    PORTB = 0;
}

static void apply(Supervisor *s, Outputs out) {
    if (out.inhibit) {
        block();
        return;
    }
    uint8_t pins = (out.arm_clock ? _BV(PB0) : 0) |
            (out.run_clock ? _BV(PB1) : 0) |
            (out.relays & K1 ? _BV(PB2) : 0) |
            (out.ready_led ? _BV(PB4) : 0) | /* MISO, gated by RUN at Q8 */
            (out.equalize || out.probe ? _BV(PB5) : 0) | /* SCK, U8/U16 select by DRV3 */
            (out.relays & K2 ? _BV(PB6) : 0) |
            (out.relays & K3 ? _BV(PB7) : 0);
    /* Normalization and policy checks take hundreds of microseconds.
       Sample PB3 again with the load still on, just before the port write
       which may qualify an RDY edge or end the extended probe. */
    if (out.recheck_current && !(PINB & _BV(PB3))) {
        block();
        supervisor_lost_current(s);
        return;
    }
    PORTB = pins;
    PORTD &= ~_BV(PD7);
}

int main(void) {
    MCUSR = 0;
    wdt_disable();  /* U6 remains active regardless of MCU resets. */
    block();
    DDRD = _BV(PD7) | _BV(PD6);
    DDRB = _BV(PB0) | _BV(PB1) | _BV(PB2) | _BV(PB4) | _BV(PB5) | _BV(PB6) | _BV(PB7);
    clock_prescale_set(clock_div_1);
    Supervisor s;
    supervisor_init(&s);
    DIDR0 = 0x3f;
    ADCSRA = _BV(ADEN) | _BV(ADPS2) | _BV(ADPS1);  /* 125 kHz */
    OCR1A = (F_CPU / 64 / 1000) * TICK_MS - 1;
    TCCR1B = _BV(WGM12) | _BV(CS11) | _BV(CS10);
    /* Fall back to internal watchdog reset on a stalled CPU after U6
       has independently revoked the permissions. */
    wdt_enable(WDTO_250MS);
    for (;;) {
        while (!(TIFR1 & _BV(OCF1A))) {}
        TIFR1 = _BV(OCF1A);
        Inputs inputs = acquire();
        Outputs outputs = supervisor_tick(&s, &inputs);
        if (TIFR1 & _BV(OCF1A)) {
            block();
            for (;;) {}  /* overrun, no further watchdog service */
        }
        apply(&s, outputs);
        PORTD ^= _BV(PD6);
        wdt_reset();
    }
}
