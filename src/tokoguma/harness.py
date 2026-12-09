"""Wire-harness definition: routes (way-points in the CAD), lengths, 3-D model.

Every harness is a poly-line through way-points taken from the CAD (connector
mouths, cable channels, notches).  The geometric length is evaluated at the
neutral pose and at both HAA limits; the cut length adds the connector tails
and a service allowance and is rounded up to 5 mm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from build123d import Cylinder, Location, Plane, Pos, Sphere, Vector

from . import layout as lay
from .assembly import LEG_CFG, LEGS, connector_ports, leg_transform
from .geom import COL, CZ, group, named
from .params import P

b, lg, m = P.body, P.leg, P.m

PLUG_TAIL = 8.0          # wire inside / behind an XT30(2+2) 90-degree plug
BRANCH = {"FL": ("M1", "CAN5"), "FR": ("M2", "CAN1"), "RL": ("M4", "CAN4"), "RR": ("M3", "CAN2")}


@dataclass
class Segment:
    """One run of a harness between two points (a harness may have branches)."""

    label: str
    pts: list                 # way-points in the body frame
    wire: str                 # conductor description
    tails: float = 0.0        # extra length for terminations at both ends
    kind: str = "pwr"         # colour key: pwr / can / usb / aux

    @property
    def geom_len(self) -> float:
        return sum(math.dist(p, q) for p, q in zip(self.pts[:-1], self.pts[1:]))


@dataclass
class Harness:
    hid: str
    name: str
    frm: str
    to: str
    connectors: str
    segments: list
    slack: float = 15.0
    qty: int = 1
    note: str = ""
    flex: str = "固定"
    extra: dict = field(default_factory=dict)   # e.g. length at HAA limits

    def seg_cut(self, s: Segment) -> float:
        geo = max(s.geom_len, self.extra.get(s.label, 0.0))
        return 5.0 * math.ceil((geo + s.tails + self.slack) / 5.0)

    @property
    def total_cut(self) -> float:
        return sum(self.seg_cut(s) for s in self.segments)


def _T(name: str, haa: float, side: int):
    T = leg_transform(name, haa)

    def f(p):
        q = T * Pos(p[0], side * p[1], p[2])
        return (q.position.X, q.position.Y, q.position.Z)

    return f


def _leg_trunk_pts(name: str, haa: float) -> list:
    """Motor-side part of the trunk: HAA upper plug -> bulkhead notch."""
    side, yaw = LEG_CFG[name]
    f = _T(name, haa, side)
    xa = lg.x_haa_flange(m) + m.conn_zc
    pts = [f((xa, 0.0, m.conn_r + 7.0)), f((xa - 10.0, 0.0, m.conn_r + 11.0)), f((xa - 26.0, 0.0, 48.0))]
    return pts


def _notch(name: str) -> tuple:
    sx = 1.0 if LEG_CFG[name][1] == 0.0 else -1.0
    sy = 1.0 if name in ("FL", "RL") else -1.0
    return sx, sy


def leg_harnesses(name: str) -> list:
    side, yaw = LEG_CFG[name]
    f0 = _T(name, 0.0, side)
    sx, sy = _notch(name)
    L2 = 0.5 * b.length
    zc = b.cable_notch_z + 5.0
    notch_out = (sx * (L2 + 2.0), sy * b.hip_y, zc)
    notch_in = (sx * (b.x_in - 2.0), sy * b.hip_y, zc)
    pb_port, hub_port = BRANCH[name]
    ports = lay.ports()
    p_pwr, _ = ports[f"PB_{pb_port}"]
    p_can, _ = ports[f"HUB_{hub_port}"]
    pwr_end = (p_pwr[0], p_pwr[1] + 14.0, p_pwr[2])
    can_end = (p_can[0] + 12.0, p_can[1], p_can[2])

    # --- W1: trunk -------------------------------------------------------
    inside = [notch_in]
    if sx > 0:      # front legs: down the front-left corner to the junction zone
        if sy > 0:
            inside += [(106.0, 54.0, 42.0), (106.0, 57.0, 10.0)]
        else:
            inside += [(106.0, -40.0, 44.0), (106.0, 20.0, 36.0), (106.0, 55.0, 12.0)]
        split = (106.0, 57.0, -8.0)             # inside the front cut-out of the deck
        pwr = [split, (100.0, 62.0, -27.0), (p_pwr[0] + 10.0, 66.0, -33.0), (p_pwr[0], 64.0, -34.0), pwr_end]
        can = [split, (103.0, p_can[1], -3.0), can_end]
    else:           # rear legs: through the cable duct above the battery
        yd = 48.0 if sy > 0 else -30.0
        inside += [(-(b.x_in - 6.0), sy * b.hip_y, 50.8), (b.x_t0 + 6.0, yd, 50.8), (b.x_joint - 4.0, 52.0 if sy > 0 else 40.0, 50.8), (-3.0, 62.0, 46.0), (6.0, 76.0, 30.0)]
        split = (18.0, 77.0, 2.0)
        pwr = [split, (p_pwr[0] + 6.0, 77.0, -22.0), (p_pwr[0], 68.0, -33.0), pwr_end]
        can = [split, (60.0, 77.0, 4.0), (100.0, 70.0, 0.0), can_end]
    # plug -> over the R plate -> bulkhead notch -> inside the body -> split point
    trunk_pts = lambda haa: _leg_trunk_pts(name, haa) + [notch_out] + inside + [split]  # noqa: E731
    trunk = Segment("trunk", list(reversed(trunk_pts(0.0))), "16AWG x2 (赤/黒) + 24AWG ツイストペア (CAN H/L), 編組スリーブ", tails=PLUG_TAIL)
    extra = {"trunk": max(sum(math.dist(p, q) for p, q in zip(pp[:-1], pp[1:])) for pp in (trunk_pts(-lg.haa_range), trunk_pts(lg.haa_range)))}
    w1 = Harness(
        f"W1-{name}", f"脚トランク {name}", f"電源ボード {pb_port} / CANハブ {hub_port}", f"{name} HAAモータ 上ポート",
        "XT30(2+2)-F(90°) ⇔ XT30U-F + 2.54mm 3Pプラグ端子台",
        [trunk, Segment("power tail", pwr, "16AWG x2", tails=8.0), Segment("CAN tail", can, "24AWG ツイストペア", tails=8.0, kind="can")],
        slack=20.0, note="HAA関節(±35°)を跨ぐ唯一のハーネス。バルクヘッド上端のUノッチを通す", flex="可動 (HAA ±35°)", extra=extra,
    )

    # --- W2: HAA lower port -> HFE lower port (static, under the yoke) -------
    xa = lg.x_haa_flange(m) + m.conn_zc
    yh = lg.y_min_flange - m.conn_zc
    w2 = Harness(
        f"W2-{name}", f"HAA→HFE {name}", "HAAモータ 下ポート", "HFEモータ 下ポート", "XT30(2+2)-F(90°) ×2",
        [Segment("chain", [f0(p) for p in ((xa + 3.0, 0.0, -42.0), (xa + 20.0, -2.0, -46.5), (-12.0, -7.0, -46.5), (-2.0, -6.0, -44.0), (0.0, yh - 4.0, -42.0))], "16AWG x2 + 24AWG ツイストペア", tails=2 * PLUG_TAIL)],
        slack=10.0, note="ヨーク床ストリップ内側を通し結束バンド2点で固定",
    )
    # --- W3: HFE upper port -> KFE upper port (static, over the bridge) -------
    yk = lg.y_mout_flange + m.conn_zc
    zch = lg.shell_or + 3.5
    w3 = Harness(
        f"W3-{name}", f"HFE→KFE {name}", "HFEモータ 上ポート", "KFEモータ 上ポート", "XT30(2+2)-F(90°) ×2",
        [Segment("chain", [f0(p) for p in ((0.0, yh + 3.0, 43.0), (0.0, yh + 5.0, 49.5), (0.0, lg.y_min_flange - 8.0, zch), (0.0, lg.y_mout_flange + 3.0, zch), (0.0, lg.y_mout_flange + 14.0, 46.0), (0.0, yk - 4.0, 42.5))], "16AWG x2 + 24AWG ツイストペア", tails=2 * PLUG_TAIL)],
        slack=10.0, note="ブリッジシェル上面のU溝に通し結束バンド2点で固定",
    )
    return [w1, w2, w3]


def body_harnesses() -> list:
    P_ = lay.ports()
    bat, _ = P_["PB_BAT"]
    adp, _ = P_["ADAPTER"]
    pre, _ = P_["PB_PRE"]
    v12, _ = P_["PB_12V"]
    est, _ = P_["PB_ESTOP"]
    pcan, _ = P_["PB_CAN"]
    hub3, _ = P_["HUB_CAN3"]
    vin, _ = P_["DCDC_VIN"]
    vout, _ = P_["DCDC_VOUT"]
    g5, _ = P_["PI_GPIO_5V"]
    gi, _ = P_["PI_GPIO_I2C"]
    imu, _ = P_["IMU_QT"]
    usb_a, _ = P_["PI_USB2"]
    usb_c, _ = P_["HUB_USB"]
    ra, _ = P_["RES_A"]
    rb, _ = P_["RES_B"]
    es, _ = P_["ESTOP"]
    fx, fy, fz = lay.LOC["fuse"].position.X, lay.LOC["fuse"].position.Y, lay.LOC["fuse"].position.Z
    out = []
    out.append(Harness(
        "W10", "バッテリ主幹", "バッテリアダプタ", "電源ボード BAT (XT60PW-M)", "アダプタ端子 → 平型ヒューズホルダ(40A) → XT60H-F",
        [
            Segment("adapter-fuse", [adp, (adp[0], adp[1] - 10.0, adp[2]), (fx - 18.0, fy, fz)], "12AWG x2 (赤/黒)", tails=10.0),
            Segment("fuse-XT60", [(fx + 18.0, fy, fz), (b.x_ti1 - 5.0, -67.5, -32.0), (b.x_joint + 6.0, -67.5, -32.0), (bat[0], -72.0, -33.0), (bat[0], bat[1] - 24.0, bat[2])], "12AWG x2 (赤/黒)", tails=12.0),
        ], slack=15.0, note="ヒューズは+側。ジョイント壁右下のスロットを通す",
    ))
    out.append(Harness(
        "W11", "プリチャージ抵抗", "電源ボード PRE/DIS_R", "50W抵抗 両端子", "ねじ端子(棒端子) ⇔ 丸端子/はんだ",
        [
            Segment("R-a", [(pre[0], pre[1] - 4.0, pre[2]), (pre[0] - 4.0, -68.0, -28.0), (lay.RES_XC - 27.0, -70.0, -10.0), ra], "18AWG", tails=10.0, kind="aux"),
            Segment("R-b", [(pre[0], pre[1] - 4.0, pre[2]), (pre[0] + 6.0, -68.0, -28.0), (lay.RES_XC + 26.0, -70.0, -10.0), rb], "18AWG", tails=10.0, kind="aux"),
        ], slack=10.0, note="デッキ右縁の切欠きを通す",
    ))
    out.append(Harness(
        "W12", "12V → DC-DC", "電源ボード 12V (Micro-Fit 3.0 2P)", "DC-DC VIN/GND", "Micro-Fit 3.0 2Pレセプタクル ⇔ はんだ",
        [Segment("12V", [(v12[0], v12[1] - 12.0, v12[2]), (78.0, -68.0, -30.0), (78.0, -69.0, -13.0), (30.0, -58.0, -13.0), (14.0, -30.0, -13.0), (12.0, 3.0, -13.0), (vin[0], vin[1], -11.5)], "20AWG x2", tails=10.0, kind="aux")],
        slack=10.0, note="デッキ右縁の切欠きから上がり、Pi の下(スペーサ高さ 6 mm のすき間)を通す",
    ))
    out.append(Harness(
        "W13", "5V → Raspberry Pi", "DC-DC VOUT/GND", "Pi GPIO pin 2,4 (5V) / 6 (GND)", "はんだ ⇔ 2.54mm 2x2 QIハウジング",
        [Segment("5V", [(vout[0], vout[1], -11.5), (15.0, 5.0, -12.5), (9.5, 3.5, -2.0), (g5[0], g5[1], g5[2] + 8.0)], "20AWG x2 (5V線は2本並列推奨)", tails=10.0, kind="aux")],
        slack=10.0, note="Pi 5 は EEPROM 設定 PSU_MAX_CURRENT=5000 とする",
    ))
    out.append(Harness(
        "W14", "USB (Pi → CANハブ)", "Pi USB2.0 Type-A", "CANハブ Type-C", "市販 USB2.0 A–C ケーブル 0.3 m",
        [Segment("USB", [(usb_a[0] + 16.0, usb_a[1], usb_a[2]), (112.0, 0.0, 12.0), (95.0, 20.0, 20.0), (40.0, 36.0, 18.0), (4.0, 30.0, 4.0), (usb_c[0] - 16.0, usb_c[1], usb_c[2])], "市販ケーブル", tails=0.0, kind="usb")],
        slack=0.0, note="市販品 0.3 m をそのまま使用(余長はデッキ上で束ねる)",
    ))
    out.append(Harness(
        "W15", "CAN (ハブ → 電源ボード)", "CANハブ CAN3", "電源ボード CAN (GH1.25 2P)", "2.54mm 3Pプラグ端子台 ⇔ GH1.25-2Pハウジング",
        [Segment("CAN", [(hub3[0] + 12.0, hub3[1], hub3[2]), (104.0, 38.0, -8.0), (112.0, 32.0, -26.0), (pcan[0] + 8.0, pcan[1], pcan[2])], "24AWG ツイストペア", tails=8.0, kind="can")],
        slack=10.0, note="電源ボードの電圧・電流監視、モータ電源ON/OFF指令用",
    ))
    out.append(Harness(
        "W16", "非常停止スイッチ", "電源ボード EM_NO", "非常停止スイッチ (a接点)", "2Pプラグ端子台 ⇔ ファストン/はんだ",
        [Segment("E-stop", [(est[0] + 8.0, est[1], est[2]), (110.0, 16.0, -10.0), (100.0, 20.0, 18.0), (es[0], es[1], es[2])], "22AWG x2", tails=10.0, kind="aux")],
        slack=80.0, note="前蓋に取付。蓋を開けられるよう余長 80 mm",
    ))
    out.append(Harness(
        "W17", "IMU (I2C)", "BNO085 STEMMA QT", "Pi GPIO pin 1,3,5,9", "市販 Qwiic(JST-SH 4P) – QIメス ケーブル 150 mm",
        [Segment("I2C", [imu, (-4.0, 30.0, 0.0), (2.0, 6.0, 8.0), (gi[0], gi[1], gi[2] + 8.0)], "市販ケーブル", tails=0.0, kind="usb")],
        slack=0.0, note="市販品 150 mm",
    ))
    return out


def all_harnesses() -> list:
    out = []
    for name in LEGS:
        out += leg_harnesses(name)
    out += body_harnesses()
    return out


# ---------------------------------------------------------------------------
# 3-D representation
# ---------------------------------------------------------------------------
def tube(pts: list, d: float):
    parts = []
    for p, q in zip(pts[:-1], pts[1:]):
        L = math.dist(p, q)
        if L < 1e-6:
            continue
        loc = Location(Plane(origin=Vector(*p), z_dir=Vector(q[0] - p[0], q[1] - p[1], q[2] - p[2])))
        parts.append(loc * Cylinder(d / 2, L, align=CZ))
    for p in pts[1:-1]:
        parts.append(Pos(*p) * Sphere(d / 2))
    out = parts[0]
    if len(parts) > 1:
        out = out + parts[1:]
    return out


DIAM = {"pwr": 7.0, "can": 3.0, "usb": 3.5, "aux": 3.0}
COLKEY = {"pwr": "cable_pwr", "can": "cable_can", "usb": "cable_usb", "aux": "cable_aux"}


def harness_model():
    kids = []
    for h in all_harnesses():
        segs = []
        for s in h.segments:
            d = 8.5 if "12AWG" in s.wire else DIAM[s.kind]
            segs.append(named(tube(s.pts, d), f"{h.hid}:{s.label}", COL[COLKEY[s.kind]]))
        kids.append(group(h.hid, segs))
    return group("harness", kids)


def table() -> list[dict]:
    rows = []
    for h in all_harnesses():
        for s in h.segments:
            rows.append({
                "id": h.hid, "name": h.name, "segment": s.label, "from": h.frm, "to": h.to, "connectors": h.connectors,
                "wire": s.wire, "route_mm": round(max(s.geom_len, h.extra.get(s.label, 0.0))), "cut_mm": int(h.seg_cut(s)),
                "flex": h.flex, "note": h.note,
            })
    return rows


if __name__ == "__main__":
    for r in table():
        print(f"{r['id']:8s} {r['segment']:13s} route={r['route_mm']:4d} cut={r['cut_mm']:4d}  {r['wire']}")
