/* Offline ATmega328P replay. This host executable has no programmer or GPIO.
 * Drive the ELF with the ADC counts and pin samples from tools.spice, compare
 * its physical port writes with the host policy trace at every watchdog edge.
 * Ideal RESET/START switches, latch, heartbeat, temperatures and 5 V rail.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <simavr/sim_avr.h>
#include <simavr/sim_elf.h>
#include <simavr/avr_adc.h>
#include <simavr/avr_ioport.h>
#include "supervisor.h"

enum { MHZ = 8, PERIOD = TICK_MS * 1000 * MHZ, SAMPLES = 2200 / TICK_MS };
typedef struct {
    unsigned ms, vb, mid, bus, current, clear, first, last, recheck;
    unsigned probe, relays, assist, ready;
} Sample;

typedef struct {
    avr_t *avr;
    avr_irq_t *pb3;
    Sample input;
    unsigned wd, tick, conversions, reads, checks, vetoes;
    avr_cycle_count_t start, before, pin, output, longest, read_delay;
} Bench;

static void require(int ok, const char *msg) {
    if (!ok) {
        fprintf(stderr, "%s\n", msg);
        exit(1);
    }
}

static void convert(struct avr_irq_t *irq, uint32_t value, void *ctx) {
    (void)irq;
    Bench *b = ctx;
    union { uint32_t raw; avr_adc_mux_t mux; } m = { .raw = value };
    unsigned n = b->conversions++;
    if (n == 0) {
        b->start = b->avr->cycle;
        if (b->before) {
            avr_cycle_count_t dt = b->start - b->before;
            require(dt >= PERIOD - 4 && dt <= PERIOD + 4, "unexpected ADC interval");
        }
        b->before = b->start;
    }
    require(n < 16 ? m.mux.kind == ADC_MUX_SINGLE && m.mux.src == n / 2 :
            n < 19 && m.mux.kind == ADC_MUX_REF && m.mux.src == 1100, "ADC order");
}

static void read_b(struct avr_irq_t *irq, uint32_t value, void *ctx) {
    (void)irq;
    Bench *b = ctx;
    b->pin = b->avr->cycle;
    unsigned want = b->reads ? b->input.last : b->input.first;
    if (((value >> 3) & 1) != want) {
        fprintf(stderr, "%u ms, PB3 read %u, got %u expected %u\n",
                b->input.ms, b->reads + 1, (value >> 3) & 1, want);
        exit(1);
    }
    ++b->reads;
}

static void write_b(struct avr_irq_t *irq, uint32_t value, void *ctx) {
    (void)irq;
    (void)value;
    Bench *b = ctx;
    b->output = b->avr->cycle;
}

static void heartbeat(struct avr_irq_t *irq, uint32_t value, void *ctx) {
    (void)irq;
    Bench *b = ctx;
    if (b->wd == (value & 1))
        return;
    b->wd = value & 1;
    b->tick++;
    require(b->conversions == 19 && b->reads == 1 + b->input.recheck &&
            b->start <= b->pin && b->pin < b->output && b->output < b->avr->cycle,
            "ADC, PB3, PORTB or WDI order");
    if (b->reads == 2) {
        b->checks++;
        if (!b->input.last) {
            b->vetoes++;
        } else {
            avr_cycle_count_t dt = b->output - b->pin;
            require(dt <= MHZ, "PB3 recheck precedes PORTB by more than 1 us");
            if (dt > b->read_delay)
                b->read_delay = dt;
        }
    }
    b->reads = b->conversions = 0;
    avr_cycle_count_t span = b->avr->cycle - b->start;
    require(span < PERIOD, "monitor overrun");
    if (span > b->longest)
        b->longest = span;
}

static avr_irq_t *signal_at(avr_t *avr, uint32_t port, int index) {
    avr_irq_t *sig = avr_io_getirq(avr, port, index);
    require(sig != NULL, "missing simulation signal");
    return sig;
}

static void watch(Bench *b, uint32_t port, int index, avr_irq_notify_t callback) {
    avr_irq_t *sig = signal_at(b->avr, port, index);
    avr_irq_set_flags(sig, avr_irq_get_flags(sig) & ~IRQ_FLAG_FILTERED);
    avr_irq_register_notify(sig, callback, b);
}

static void read_row(FILE *file, Sample *s, unsigned index) {
    char line[128], tail;
    unsigned ambiguous, phase, trip, ready;
    require(fgets(line, sizeof line, file) && strchr(line, '\n'), "missing ADC row");
    int n = sscanf(line, "%4u,%4u,%4u,%4u,%4u,%1u,%1u,%1u,%1u,%1u,%1u,%1u,%1u,%1u,%1u,%2u,%1u %c",
                   &s->ms, &s->vb, &s->mid, &s->bus, &s->current, &s->clear,
                   &s->first, &s->last, &s->recheck, &ambiguous, &s->probe, &s->relays,
                   &s->assist, &s->ready, &phase, &trip, &ready, &tail);
    require(n == 17 && s->ms == TICK_MS * index && s->vb < 1024 && s->mid < 1024 &&
            s->bus < 1024 && s->current < 1024 && s->clear < 2 && s->first < 2 &&
            s->last < 2 && s->recheck < 2 && s->relays < 8 && s->probe < 2 &&
            s->ready < 2 && s->assist < 2, "invalid ADC row");
}

static void drive(Bench *b, unsigned pd) {
    const Sample *s = &b->input;
    const unsigned levels[8] = {s->vb, s->mid, s->bus, s->current, 512, 512, 501, 501};
    for (int i = 0; i < 6; i++)
        avr_raise_irq(signal_at(b->avr, AVR_IOCTL_IOPORT_GETIRQ('D'), i), (pd >> i) & 1);
    avr_raise_irq(b->pb3, s->first);
    /* simavr 1.6 truncates mV * 1023 / AVCC. */
    for (int i = 0; i < 8; i++)
        avr_raise_irq(signal_at(b->avr, AVR_IOCTL_ADC_GETIRQ, i), (levels[i] * 5000 + 1022) / 1023);
    avr_cycle_count_t deadline = b->avr->cycle + 2 * PERIOD;
    unsigned tick = b->tick;
    bool change = s->first != s->last;
    while (tick == b->tick) {
        int state = avr_run(b->avr);
        /* Wait until the PINB instruction has completed. A write from
           inside its read callback can be overwritten by simavr. */
        if (change && b->reads == 1) {
            avr_raise_irq(b->pb3, s->last);
            change = false;
        }
        require(state != cpu_Done && state != cpu_Crashed && b->avr->cycle < deadline, "missed WDI");
    }
}

int main(int argc, char **argv) {
    require(argc == 3, "usage: verify-avr pwr1.elf adc/nominal.csv");
    FILE *file = fopen(argv[2], "r");
    require(file != NULL, "opening ADC trace");
    char row[256];
    require(fgets(row, sizeof row, file) != NULL, "missing header");
    row[strcspn(row, "\r\n")] = 0;
    require(!strcmp(row, "ms,vb,mid,bus,current,clear,k2_current,k2_final,recheck,indeterminate,"
                         "probe,relays,assist,rdy,phase,trip,bus_ready"), "unexpected columns");

    elf_firmware_t fw = {0};
    require(!elf_read_firmware(argv[1], &fw), "reading ELF");
    avr_t *avr = avr_make_mcu_by_name("atmega328p");
    require(avr && !avr_init(avr), "creating virtual MCU");
    fw.frequency = MHZ * 1000000;
    fw.vcc = fw.avcc = fw.aref = 5000;
    avr_load_firmware(avr, &fw);
    Bench b = { .avr = avr, .pb3 = signal_at(avr, AVR_IOCTL_IOPORT_GETIRQ('B'), 3),
                .input = { .vb = 567, .mid = 80, .current = 24, .clear = 1 } };
    watch(&b, AVR_IOCTL_ADC_GETIRQ, ADC_IRQ_OUT_TRIGGER, convert);
    watch(&b, AVR_IOCTL_IOPORT_GETIRQ('B'), IOPORT_IRQ_REG_PIN, read_b);
    watch(&b, AVR_IOCTL_IOPORT_GETIRQ('B'), IOPORT_IRQ_REG_PORT, write_b);
    watch(&b, AVR_IOCTL_IOPORT_GETIRQ('D'), 6, heartbeat);

    unsigned index = 0, armed = 0, running = 0, clear_n = 0, pb = 0;
    bool entered = false;
    Sample *s = &b.input;
    while (index < SAMPLES) {
        if (entered) {
            read_row(file, s, ++index);
            if (!s->clear)
                clear_n = armed = running = 0;
        } else if (pb & 4) {
            s->mid = s->vb; /* ideal K1 at the start */
        }
        /* Let the cold lockout expire, then press and release both switches. */
        unsigned reset = b.tick >= 2700 && b.tick < 2730;
        unsigned start = b.tick >= 2800 && b.tick < 2830;
        unsigned pd = (!reset) | ((!start) << 1) | ((!(b.tick / 5 % 2)) << 2) |
                      (clear_n << 3) | (armed << 4) | (running << 5);
        drive(&b, pd);
        avr_ioport_state_t d = {0}, p = {0};
        avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE('B'), &p);
        avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE('D'), &d);
        require(d.ddr == 0xc0 && p.ddr == 0xf7, "pin directions");
        pb = p.port;
        clear_n = !(d.port & 0x80) && s->clear;
        running = clear_n && (running || (armed && (pb & 2)));
        armed = clear_n && (armed || (pb & 1));
        if (!entered) {
            require(b.tick < 3100, "no K3");
            entered = pb == 0x84;
            continue;
        }
        unsigned expected = ((s->relays & K1) << 2) | ((s->relays & (K2 | K3)) << 5) |
                            ((s->assist | s->probe) << 5) | (s->ready << 4);
        if (pb != expected || !!(d.port & 0x80) != !s->relays) {
            fprintf(stderr, "%s %u ms PORTB %u expected %u PORTD %u\n",
                    argv[2], s->ms, pb, expected, d.port);
            return 1;
        }
    }
    require(fgetc(file) == EOF && !ferror(file), "extra data");
    fclose(file);
    printf("%s %u samples, %u PB3 rechecks (%u vetoes), max ADC to WDI %.3f us, "
           "max accepted recheck to PORTB %.3f us\n", argv[2], index, b.checks, b.vetoes,
           b.longest / (double)MHZ, b.read_delay / (double)MHZ);
    avr_terminate(avr);
    return 0;
}
