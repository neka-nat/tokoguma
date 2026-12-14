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
