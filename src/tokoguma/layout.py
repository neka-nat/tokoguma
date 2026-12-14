"""Fastener datums shared by the bulkheads and their mating parts."""

from .params import P

b = P.body


def seat_pattern() -> tuple[list, list]:
    """(screw, pin) offsets (dy, dz) of the HAA output pattern on a bulkhead."""
    import math

    m = P.m
    r = m.out_pcd / 2
    screws = [
        (
            r * math.sin(math.radians(m.out_hole_phase + 60 * k)),
            r * math.cos(math.radians(m.out_hole_phase + 60 * k)),
        )
        for k in range(6)
    ]
    pins = [
        (
            r * math.sin(math.radians(m.out_pin_phase + 120 * k)),
            r * math.cos(math.radians(m.out_pin_phase + 120 * k)),
        )
        for k in range(3)
    ]
    return screws, pins
