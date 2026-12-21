"""Independent DC endpoint check for PWR1's K2 contact test.

C50 is open at equilibrium. This supplements the correlated transients in
tools.spice. The assumed errors are for sensitivity, including an extrapolation
of the U14 transfer near ground. No moving contact or safety rating is inferred.
"""

import numpy as np

from .battery import LOW
from .power import LIMIT_TOP_K


def window():
    """Extrema over independent resistor, supply, drive and offset endpoints."""
    # One bit per endpoint. R86 loads the assumed ideal amplifier output.
    bits = np.arange(1 << 15)

    def end(bit):
        return 2 * ((bits >> bit) & 1) - 1

    def resistor(number, nominal):
        spread = 0.003 if 89 <= number <= 92 else 0.02
        return nominal * (1 + spread * end(number - 86))

    vcc = 5 + 0.3 * end(0)
    r87, r88 = resistor(87, 1e3), resistor(88, 1e6)
    r89, r90 = resistor(89, 100e3), resistor(90, LOW)
    r91, r92 = resistor(91, LIMIT_TOP_K * 1000), resistor(92, 10e3)
    r93, r94, r95 = resistor(93, 10e3), resistor(94, 2.2e3), resistor(95, 47e3)
    lo = vcc * r90 / (r89 + r90) + 0.003 * end(10)
    hi = vcc * r92 / (r91 + r92) + 0.003 * end(11)
    # Positive leakage flows into the pin or the pair of open drains.
    pin, drains = 1e-6 * end(12), 1e-6 * end(13)
    vol = 0.175 * (1 + end(14)) / 2

    # At the low comparator's crossing K2_F = lo. For the rising crossing
    # K2_OK is still driven low. Before the falling crossing it is floating.
    ok = (vcc / r93 + lo / r88 - drains - pin * r95 / (r94 + r95)) / (
        1 / r93 + 1 / r88 + 1 / (r94 + r95)
    )
    rise = lo + (lo - vol) * r87 / r88
    fall = lo + (lo - ok) * r87 / r88
    # Positive feedback is weakest at the low boundary of the open window.
    pb3_high = (ok - pin * r94) * r95 / (r94 + r95)
    pb3_low = (vol - pin * r94) * r95 / (r94 + r95)

    # Threshold current is monotonic in RS2, gain and output error. Apply
    # their extreme combinations analytically to each voltage interval.
    err = 0.024
    slope_min = 0.004 * 0.98 * 200 * 0.997
    slope_max = 0.004 * 1.02 * 200 * 1.003
    out = {
        "corners": len(bits),
        "hysteresis_min_V": float((rise - fall).min()),
        "low_margin_V": float((0.3 * vcc - pb3_low).min()),
        "high_margin_V": float((pb3_high - 0.6 * vcc).min()),
        "zero_margin_V": float(fall.min() - max(0.010, err)),
    }
    for name, v in (("rise", rise), ("fall", fall), ("upper", hi)):
        out[f"{name}_min_V"] = float(v.min())
        out[f"{name}_max_V"] = float(v.max())
        out[f"{name}_min_A"] = (float(v.min()) - err) / slope_max
        out[f"{name}_max_A"] = (float(v.max()) + err) / slope_min
    # Assume the 8 series loads at +2% and Q12 at 1 ohm. All their DC
    # current goes through RS2, with no credit for the other BUS loads.
    for bus in (30, 32, 42):
        load = bus / (8 * 30 * 1.02 + 1)
        out[f"load_{bus}_min_A"] = load
        out[f"margin_{bus}_A"] = load - out["rise_max_A"]
        out[f"margin_{bus}_V"] = slope_min * load - err - out["rise_max_V"]
    return out


if __name__ == "__main__":
    for name, value in window().items():
        print(f"{name:22} {value:.8g}")
