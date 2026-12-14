"""Assembly tooling and test coupons for the legs and frame."""

from functools import cache

from build123d import Pos, Rot

from . import interfaces as i
from .files import PRINT_MATERIAL, Part
from .geom import TO_X, TO_Y, box, cut, cyl_y, cyl_z, hexagon
from .parts_body import body_half
from .params import P


@cache
def rod_jig():
    # Measure actual centre distance after setting the two lock nuts.
    return cut(box(0, 210, 0, 32, 0, 8), [cyl_z(6, -1, 9, x, 16) for x in (15, 195)])


def coupon():
    """Same print orientation as the thigh. Open the key pocket upward."""
    # Local stock for the blind M6 pilot, and a 9 mm station for the
    # lever bushing. Keep one flat bed face at y=60.7.
    sheet = box(-30, 100, 48.5, 60.7, -30, 30) + cyl_y(18, 45, 48.5, 55, -15)
    return cut(
        sheet,
        [
            i.seat_pocket(61),
            cyl_y(22.05, 47, 55.5, 48, 10),
            cyl_y(19.5, 48, 62, 48, 10),
            cyl_y(P.f.insert_m3[0], 47, 56.5, 40, -15),
            cyl_y(8, 44, 59, 55, -15),
            box(68, 101, 47, 51.7, -31, 31),
            cyl_y(10.2, 47, 62, 82, 10),
            Pos(82, 51.6, 10) * TO_Y * hexagon(14.3, 3.1),
            cyl_y(8.4, 47, 62, 82, -15),
        ],
    )


@cache
def frame_coupons():
    """Interlocking tabs from opposite sides of one half. Print as on the full shell."""
    def sample(sign):
        return body_half() & box(-10, 25, 57.75 * sign, 82 * sign, -52, 59)

    return (
        Part("J05", sample(1), 1, PRINT_MATERIAL, "中央左前の重ね部。ガイドと溝、M5通し穴を確認", TO_X),
        Part("J06", sample(-1), 1, PRINT_MATERIAL, "組立時に水平に180°回してJ05の段に重ねる", TO_X),
    )


def parts():
    bridge = i.thigh() & box(-14, 14, 47, 67, -125, -65)
    like_thigh = Rot(0, 0, 45) * Rot(-90, 0, 0)
    return [
        Part("J02", rod_jig(), 1, "Al t8", "芯間180。Ø6はピンに合わせて仕上げる", sheet=True),
        Part(
            "J03",
            coupon(),
            1,
            PRINT_MATERIAL,
            "M01、608、M3/M6止まり穴、M03。穴方向別の確認は本体でも行う",
            like_thigh,
        ),
        Part("J04", bridge, 1, PRINT_MATERIAL, "大腿中央60 mm。斜面と天井幅3の垂れを端面で確認", like_thigh),
        *frame_coupons(),
    ]
