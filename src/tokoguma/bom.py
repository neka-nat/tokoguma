"""Bill of materials: printed parts, purchased parts, fasteners, harness."""

from __future__ import annotations

import csv
import math
from collections import OrderedDict
from pathlib import Path

from build123d import Plane, Pos, Rot, mirror

from . import harness as hz
from . import layout as lay
from . import parts_body as pb
from . import parts_leg as pl
from .params import P

DENSITY = 1.15            # g/cm^3, PA12-CF class filament
FILL = 0.70               # effective fill (4 perimeters + 40 % infill)
MOTOR_MASS = P.m.mass


def _mx(shape):
    return mirror(shape, about=Plane.XZ)


def printed_parts() -> list[dict]:
    """Every printed part: shape in its print orientation (bed = z=0)."""
    to_bed_y_down = Rot(-90, 0, 0)      # +y face goes down
    to_bed_y_up = Rot(90, 0, 0)         # -y face goes down
    rows = [
        ("yoke_in_L", pl.yoke_in(), 2, to_bed_y_down, "PA12-CF", "P_in外側面を下。R板の穴上部のみサポート"),
        ("yoke_in_R", _mx(pl.yoke_in()), 2, to_bed_y_up, "PA12-CF", "yoke_in_L の鏡像"),
        ("yoke_out", pl.yoke_out(), 4, to_bed_y_down, "PA12-CF", "P_out外側面を下。サポート不要"),
        ("thigh", pl.thigh(), 4, to_bed_y_down, "PA12-CF", "外側面を下(ハブ座が上)。積層は曲げ面内"),
        ("crank", pl.crank(), 4, to_bed_y_up, "PA12-CF", "内側面を下。ナットポケットは上面"),
        ("shank_L", pl.shank(), 2, Rot(0, -90, 0), "PA12-CF", "背面(ウェブ側)を下。左脚(FL, RL)用"),
        ("shank_R", _mx(pl.shank()), 2, Rot(0, -90, 0), "PA12-CF", "shank_L の鏡像。右脚(FR, RR)用"),
        ("seat_spacer", pb.seat_spacer(), 4, Rot(0, -90, 0), "PA12-CF", "100%充填"),
        ("bulkhead", pb.bulkhead(), 2, Rot(0, 90, 0), "PA12-CF", "外面を下。前後共通"),
        ("tub_front", pb.tub_front(), 1, Rot(0, 0, 0), "PA12-CF / PETG-CF", "床面を下。サポート不要"),
        ("tub_rear", pb.tub_rear(), 1, Rot(0, 0, 0), "PA12-CF / PETG-CF", "床面を下。バッテリ開口上辺はブリッジ"),
        ("deck", pb.deck(), 1, Rot(0, 0, 0), "PETG", ""),
        ("cable_tray", pb.cable_tray(), 1, Rot(0, 0, 0), "PETG", "リップを上"),
        ("lid_front", pb.lid_front(), 1, Rot(180, 0, 0), "PETG", "上面を下(外観面)"),
        ("lid_rear", pb.lid_rear(), 1, Rot(180, 0, 0), "PETG", "上面を下(外観面)"),
    ]
    out = []
    for name, shape, qty, rot, mat, note in rows:
        s = rot * shape
        bb = s.bounding_box()
        s = Pos(-0.5 * (bb.min.X + bb.max.X), -0.5 * (bb.min.Y + bb.max.Y), -bb.min.Z) * s
        bb = s.bounding_box()
        vol = shape.volume / 1000.0
        out.append({
            "name": name, "shape": s, "model": shape, "qty": qty, "material": mat, "note": note,
            "volume_cm3": vol, "mass_g": vol * DENSITY * FILL,
            "bbox": (bb.size.X, bb.size.Y, bb.size.Z),
        })
    return out


def purchased() -> list[dict]:
    """Purchased components (everything that is not printed and not a screw)."""
    R = []

    def add(cat, name, spec, qty, unit_mass_g=0.0, note=""):
        R.append({"category": cat, "name": name, "spec": spec, "qty": qty, "unit_mass_g": unit_mass_g, "note": note})

    add("アクチュエータ", "RobStride RS02", "QDD一体型関節モジュール 17 N·m peak / 48 V / CAN 1 Mbps (ドライバ内蔵)", 12, MOTOR_MASS * 1000, "HAA/HFE/KFE 各4。CAN ID を 1–3 (脚ごと) に設定")
    add("電源", "RobStride Power Supply Board V1.3", "入力20–65 V, 4分岐(各20 A定格), プリチャージ, 非常停止入力, 5/12/24 V出力, CAN監視", 1, 120, "モータドライバは RS02 内蔵のため、本ボードが電源分配・保護を担う")
    add("電源", "プリチャージ/放電抵抗", "アルミ外装巻線抵抗 50 W 5–10 Ω (RX24-50W 相当)", 1, 30, "電源ボード PRE/DIS_R に接続")
    add("電源", "マキタ BL4040", "40Vmax (36 V) 4.0 Ah Li-ion, 144 Wh, 133×82×71 mm, 約1.0 kg", 1, 1000, "充電器 DC40RA 等。2.5 Ah の BL4025 も可")
    add("電源", "マキタ40Vmax用 電源取り出しアダプタ", "市販品 (端子台+レール, 12AWGリード付)", 1, 120, "床スロット穴に M3 で固定。寸法は現物合わせ")
    add("電源", "インライン平型ヒューズホルダ + ヒューズ", "ATC/ATO 40 A, 12AWG", 1, 25, "バッテリ+側")
    add("電源", "Pololu D36V50F5", "降圧DC-DC 5 V 5.5 A (入力 5.5–50 V)", 1, 7, "12 V出力 → Pi 5 の 5 V")
    add("電源", "非常停止押ボタンスイッチ Ø16", "パネル取付 Ø16, 1a接点以上, プッシュロック・ターンリセット", 1, 25, "前蓋に取付")
    add("制御", "Raspberry Pi 5 (8 GB)", "85×56 mm, 取付穴 58×49 M2.5", 1, 46, "")
    add("制御", "Raspberry Pi Active Cooler", "純正", 1, 20, "")
    add("制御", "microSD カード", "64 GB A2", 1, 1, "")
    add("制御", "RobStride USB-CAN HUB V03", "USB2.0 Type-C → CAN×5 (SocketCAN/gs_usb), 65×55 mm", 1, 25, "CAN1,2,4,5=脚, CAN3=電源ボード")
    add("制御", "Adafruit BNO085 (#4754)", "9軸IMU, I2C (STEMMA QT)", 1, 3, "")
    add("機構", "深溝玉軸受 608ZZ", "8×22×7", 8, 12, "膝 2個/脚")
    add("機構", "ロッドエンド M6 メネジ", "ISO 12240-4 Kシリーズ 穴径6, 球幅9 (PHS6 相当), 右ねじ", 8, 25, "プッシュロッド両端")
    add("機構", "全ねじ M6×140", "寸切りボルト M6 (150 mm 品を 140 mm に切断可)", 4, 25, "プッシュロッド。芯間 180 mm に調整")
    add("機構", "カラー 内径8×外径12×L4", "金属スペーサ", 4, 2, "膝ベアリング間")
    add("機構", "シムリング 8×12×0.5", "", 4, 0.3, "膝 内側")
    add("機構", "ゴム足 (球面, M6おねじ)", "Ø32 程度の球面ゴムクッション ボルト付", 4, 20, "相当品可。スカッシュボール接着でも代替可")
    add("機構", "平行ピン Ø4×10", "JIS B 1354 m6", 24, 1, "大腿・クランクの出力フランジ位置決め")
    add("機構", "平行ピン Ø4×16", "JIS B 1354 m6", 12, 1.5, "HAA出力フランジ–スペーサ–バルクヘッド")
    add("スペーサ", "六角スペーサ M2.5×6 (メス-メス)", "黄銅", 4, 0.5, "Pi 5")
    add("スペーサ", "六角スペーサ M3×6 (メス-メス)", "黄銅", 4, 0.8, "CANハブ")
    add("スペーサ", "六角スペーサ M2×4 (メス-メス)", "黄銅", 3, 0.3, "DC-DC")
    add("スペーサ", "六角スペーサ M2.5×5 (メス-メス)", "黄銅", 4, 0.5, "IMU")
    add("配線部材", "AMASS XT30(2+2)-F.G.B", "ケーブル側プラグ(90°出線), 電源20 A + 信号1 A", 24, 1, "脚1本あたり6個(うち1個は終端プラグ)")
    add("配線部材", "AMASS XT30U-F", "電源ボード分岐用", 4, 1, "")
    add("配線部材", "AMASS XT60H-F", "電源ボード BAT 用", 1, 4, "")
    add("配線部材", "2.54 mm 3P プラグ端子台", "CANハブ DB2ERC-2.54-3P の相手側 (15EDGK-2.54-3P 相当)", 5, 1, "ハブ付属の場合あり")
    add("配線部材", "Micro-Fit 3.0 2P レセプタクル + 圧着端子", "電源ボード 12 V 出力用", 1, 1, "")
    add("配線部材", "GH1.25 2P ハウジング付ケーブル", "電源ボード CAN 用", 1, 1, "")
    add("配線部材", "QI 2×2 ハウジング + コンタクト", "Pi GPIO 5V/GND", 1, 1, "")
    add("配線部材", "抵抗 120 Ω 1/4 W", "CAN 終端 (各脚 KFE モータ下ポートのプラグ内)", 4, 0.3, "")
    add("配線部材", "USB2.0 ケーブル Type-A – Type-C 0.3 m", "市販品", 1, 15, "W14")
    add("配線部材", "Qwiic(JST-SH 4P) – QIメス ケーブル 150 mm", "市販品", 1, 3, "W17")
    add("配線部材", "結束バンド 100 mm", "幅2.5 mm", 50, 0.3, "")
    add("配線部材", "編組スリーブ Ø6–8 / 熱収縮チューブ", "", 1, 20, "約 1.5 m")
    return R


def fasteners() -> list[dict]:
    F: OrderedDict = OrderedDict()

    def add(name, qty, use):
        if name not in F:
            F[name] = {"name": name, "qty": 0, "use": []}
        F[name]["qty"] += qty
        F[name]["use"].append(f"{use}×{qty}")

    n = 4  # legs
    add("六角穴付ボタンボルト M3×10", 27 * n, "モータ取付フランジ (9本×3台/脚)")
    add("六角穴付ボルト M4×16", 12 * n, "大腿ハブ6 + HAA座6 /脚")
    add("六角穴付ボルト M4×12", 6 * n, "クランク /脚")
    add("平ワッシャ M4 (小形丸 Ø8)", 18 * n, "出力フランジ締結")
    add("六角穴付ボルト M3×50", 4 * n, "ブリッジ通しボルト /脚")
    add("六角穴付ボルト M3×45", 2 * n, "ブリッジ (インサート側) /脚")
    add("Uナット M3", 4 * n, "ブリッジ通しボルト")
    add("平ワッシャ M3", 4 * n + 4, "ブリッジ, アダプタ")
    add("六角ボルト M8×50 (半ねじ)", 1 * n, "膝軸")
    add("Uナット M8", 1 * n, "膝軸")
    add("平ワッシャ M8 (t1.6)", 2 * n, "膝 外側シム + ナット座")
    add("六角ボルト M6×20", 2 * n, "クランクピン / レバーピン")
    add("六角ナット M6 3種(薄形)", 2 * n, "ピン用 (ポケットに挿入)")
    add("六角ナット M6", 2 * n, "プッシュロッド ロックナット")
    add("平ワッシャ M6 (t1.6)", 2 * n, "ロッドエンド–クランク/レバー間")
    add("平ワッシャ M6 (t1.0)", 2 * n, "ピンボルト頭下")
    ins3 = 2 * n + len(lay.bulkhead_screws()) * 2 + len(lay.joint_screws()) + 16 + 4 + 4 + 4 + 4
    add("熱圧入インサート M3 (外径約4.6×L5.7)", ins3, "ブリッジ, バルクヘッド, ジョイント, 蓋, 電源ボード, デッキ, トレイ, 抵抗")
    add("熱圧入インサート M6 (外径約8×L12.7)", n, "ゴム足")
    add("六角穴付ボタンボルト M3×12", len(lay.bulkhead_screws()) * 2, "バルクヘッド–タブ")
    add("六角穴付ボタンボルト M3×10", len(lay.joint_screws()), "前後タブ ジョイント")
    add("六角穴付ボタンボルト M3×8", 16 + 4 + 4 + 4, "蓋16, ケーブルトレイ4, デッキ4, 抵抗4")
    add("六角穴付ボタンボルト M3×6", 4 + 8, "電源ボード4, CANハブ8")
    add("なべ小ねじ M2.5×5", 16, "Pi 5, IMU")
    add("なべ小ねじ M2×4", 6, "DC-DC")
    add("六角穴付ボルト M3×10 + ナット", 4, "バッテリアダプタ")
    return list(F.values())


def wire_totals() -> list[dict]:
    """Total cut length per conductor type (leg harnesses already x4 in the table)."""
    tot: OrderedDict = OrderedDict()
    for r in hz.table():
        w = r["wire"]
        L = r["cut_mm"]
        if "市販" in w:
            continue
        if "16AWG" in w:
            tot["シリコン電線 16AWG 赤"] = tot.get("シリコン電線 16AWG 赤", 0) + L
            tot["シリコン電線 16AWG 黒"] = tot.get("シリコン電線 16AWG 黒", 0) + L
            if "24AWG" in w:
                tot["ツイストペア 24AWG (CAN)"] = tot.get("ツイストペア 24AWG (CAN)", 0) + L
        elif "24AWG" in w:
            tot["ツイストペア 24AWG (CAN)"] = tot.get("ツイストペア 24AWG (CAN)", 0) + L
        elif "12AWG" in w:
            tot["シリコン電線 12AWG 赤"] = tot.get("シリコン電線 12AWG 赤", 0) + L
            tot["シリコン電線 12AWG 黒"] = tot.get("シリコン電線 12AWG 黒", 0) + L
        elif "18AWG" in w:
            tot["電線 18AWG"] = tot.get("電線 18AWG", 0) + L
        elif "20AWG" in w:
            tot["電線 20AWG (2芯)"] = tot.get("電線 20AWG (2芯)", 0) + 2 * L
        elif "22AWG" in w:
            tot["電線 22AWG (2芯)"] = tot.get("電線 22AWG (2芯)", 0) + 2 * L
    return [{"wire": k, "total_mm": v, "order_m": math.ceil(v * 1.3 / 500.0) * 0.5} for k, v in tot.items()]


def mass_budget() -> dict:
    pr = sum(p["mass_g"] * p["qty"] for p in printed_parts())
    pu = sum(p["unit_mass_g"] * p["qty"] for p in purchased())
    fa = 4 * 95.0 + 60.0          # screws, nuts, washers, inserts (estimate)
    wi = 260.0                    # wires
    return {"printed_g": pr, "purchased_g": pu, "fasteners_g": fa, "wiring_g": wi, "total_g": pr + pu + fa + wi}


def write_csv(outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    with open(outdir / "bom_printed.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["part", "qty", "material", "volume_cm3", "est_mass_g_each", "bbox_x", "bbox_y", "bbox_z", "note"])
        for p in printed_parts():
            w.writerow([p["name"], p["qty"], p["material"], f"{p['volume_cm3']:.1f}", f"{p['mass_g']:.0f}", *(f"{v:.1f}" for v in p["bbox"]), p["note"]])
    with open(outdir / "bom_purchased.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["category", "name", "spec", "qty", "unit_mass_g", "note"])
        for p in purchased():
            w.writerow([p["category"], p["name"], p["spec"], p["qty"], p["unit_mass_g"], p["note"]])
    with open(outdir / "bom_fasteners.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "qty", "use"])
        for p in fasteners():
            w.writerow([p["name"], p["qty"], " / ".join(p["use"])])
    with open(outdir / "bom_harness.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "name", "segment", "from", "to", "connectors", "wire", "route_mm", "cut_mm", "flex", "note"])
        for r in hz.table():
            w.writerow([r[k] for k in ("id", "name", "segment", "from", "to", "connectors", "wire", "route_mm", "cut_mm", "flex", "note")])
        w.writerow([])
        w.writerow(["wire", "total_cut_mm", "order_m (30% spare)"])
        for t in wire_totals():
            w.writerow([t["wire"], t["total_mm"], t["order_m"]])


def write_markdown(path: Path) -> None:
    """docs/bom.md - generated, do not edit by hand."""
    L = []
    A = L.append
    A("# tokoguma BOM (部品表)\n")
    A("> `uv run tokoguma build` で CAD から自動生成。手で編集しないこと。\n")
    mb = mass_budget()
    A(f"推定総質量: **{mb['total_g'] / 1000:.1f} kg** (造形品 {mb['printed_g'] / 1000:.2f} kg / 購入品 {mb['purchased_g'] / 1000:.2f} kg / ねじ類 {mb['fasteners_g'] / 1000:.2f} kg / 配線 {mb['wiring_g'] / 1000:.2f} kg)\n")
    A("## 1. 3Dプリント部品 (フレーム)\n")
    A("| 部品 | 数量 | 材料 | 体積 [cm³] | 推定質量/個 [g] | 造形姿勢での外形 X×Y×Z [mm] | 備考 |")
    A("|---|---:|---|---:|---:|---|---|")
    n = 0
    for p in printed_parts():
        n += p["qty"]
        A(f"| `{p['name']}` | {p['qty']} | {p['material']} | {p['volume_cm3']:.1f} | {p['mass_g']:.0f} | {p['bbox'][0]:.0f}×{p['bbox'][1]:.0f}×{p['bbox'][2]:.0f} | {p['note']} |")
    A(f"\n合計 {n} 個 / 15 種。STL は `out/stl/` (造形姿勢・ベッド面 z=0)、STEP は `out/step/parts/`。質量は密度 {DENSITY} g/cm³ × 充填係数 {FILL} の概算。\n")
    A("## 2. 購入部品\n")
    A("| 区分 | 品名 | 仕様 | 数量 | 備考 |")
    A("|---|---|---|---:|---|")
    for p in purchased():
        A(f"| {p['category']} | {p['name']} | {p['spec']} | {p['qty']} | {p['note']} |")
    A("\n## 3. ねじ・インサート類\n")
    A("| 品名 | 数量 | 使用箇所 |")
    A("|---|---:|---|")
    for p in fasteners():
        A(f"| {p['name']} | {p['qty']} | {' / '.join(p['use'])} |")
    A("\n数量は正味。予備として各 10 % 程度を追加手配のこと。\n")
    A("## 4. ハーネス (切断長)\n")
    A("経路長は CAD 上の経路(コネクタ口元・ケーブル溝・ノッチを通る折れ線)から算出。切断長 = 経路長(可動ハーネスは HAA ±35° での最大値) + 端末処理長 + 余長 を 5 mm 単位に切り上げ。\n")
    A("| ID | 名称 | 区間 | 接続元 → 接続先 | コネクタ | 電線 | 経路長 [mm] | **切断長 [mm]** | 可動 |")
    A("|---|---|---|---|---|---|---:|---:|---|")
    for r in hz.table():
        A(f"| {r['id']} | {r['name']} | {r['segment']} | {r['from']} → {r['to']} | {r['connectors']} | {r['wire']} | {r['route_mm']} | **{r['cut_mm']}** | {r['flex']} |")
    A("\n### 電線の総必要長\n")
    A("| 電線 | 総切断長 [mm] | 手配長 [m] (予備30%) |")
    A("|---|---:|---:|")
    for t in wire_totals():
        A(f"| {t['wire']} | {t['total_mm']} | {t['order_m']} |")
    A("\nCAN 終端: 各脚 KFE モータの空きポートに 120 Ω 入り XT30(2+2)-F プラグ ×4、ハブ側は DIP スイッチで 120 Ω ON。\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
