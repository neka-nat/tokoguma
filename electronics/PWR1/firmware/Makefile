# Review builds only. No device programming or fuse writes.
BUILD ?= build
COMMON = -std=c11 -Os -pedantic -Wall -Wextra -Werror
BG_5V ?= 225
AVR = -DPWR1_BG_5V=$(BG_5V) -mmcu=atmega328p -DF_CPU=8000000UL -ffunction-sections -fdata-sections
.PHONY: all test avr force

all: test

$(BUILD):
	mkdir -p "$@"

test: $(BUILD)/test
	"$<"

$(BUILD)/test: supervisor.c supervisor.h test.c | $(BUILD)
	$(CC) $(COMMON) supervisor.c test.c -o "$@"

avr: $(BUILD)/pwr1.elf
	avr-size "$<"

$(BUILD)/pwr1.elf: supervisor.c supervisor.h avr.c force | $(BUILD)
	avr-gcc $(COMMON) $(AVR) -Wl,--gc-sections supervisor.c avr.c -o "$@"

# Optional offline replay of precomputed tools.spice traces.
SPICE ?= ../../../out/spice
SIMAVR_LIBS ?= -lsimavr
TRACES ?= nominal return_55 return_55_healthy test_load_open_4 late_1119 edge_2.2_300 edge_2.2_5 edge_2.2_2 \
          load_edge_670_2.31_10 load_edge_670_2.31_5 notch_2.09_1 notch_2.09_2 bound_42_26 bound_42_27 \
          end_edge_2 end_edge_5 end_load_216_5 end_load_670_5 late_1159 late_1161 pi_load_670_5 \
          mid_left_1321 mid_left_1337 mid_right_1335 mid_right_1337 mid_leak_39_300 mid_leak_39_330 mid_bounce_2.2_10 mid_after_1373 \
          late_1321 bypass_end_edge_2 cap470_42_25 cap470_42_26

REPLAY_JOBS ?= 4
.PHONY: simulate simulate-all
simulate: $(BUILD)/verify-avr $(BUILD)/pwr1.elf
	@set -e; for trace in $(TRACES); do \
		"$<" "$(BUILD)/pwr1.elf" "$(SPICE)/adc/$$trace.csv"; \
	done

# Use the generated manifest rather than a wildcard. Reject a missing trace,
# duplicate or stale file, including half-step repeats.
simulate-all: $(BUILD)/verify-avr $(BUILD)/pwr1.elf
	python3 replay_all.py "$(SPICE)" "$<" "$(BUILD)/pwr1.elf" --jobs "$(REPLAY_JOBS)"

$(BUILD)/verify-avr: simavr.c supervisor.h | $(BUILD)
	$(CC) -std=c11 -O2 -Wall -Wextra -Werror $(SIMAVR_CPPFLAGS) simavr.c $(SIMAVR_LIBS) -o "$@"
