"""Purchases and wiring for one assembled robot."""

from .. import assembly as a
from .. import body
from ..files import write_csv
from ..params import P
from . import assembly, battery, radiator, wiring


def purchases():
    b = P.body
    rails = len(b.rail_axes)
    inserts = len(body.COVER)
    edges = len(body.DECK_PORTS)
    yield from [
        ("motor", "RobStride RS02", 12, "HAA・HFE・KFE。現物のねじ深さと許容複合荷重確認"),
        ("rod_end", "THK PHS6 右ねじ", 8, "給脂部・首元Ø13・回転角を照合"),
        ("tie_rod", "M6×1 寸切り L140＋M6ナット2個", 4, "大阪魂 42198003。切断不要。J02で芯間180。ねじ込み各10目安"),
        ("shoulder", "NBK SBSM-M5-6-10", 8, "Ø6平滑部10、M5×0.8ねじ部9.5。強度・緩み評価"),
        ("spacer", "6.4×12×1.6 平座金", 8, "球の外側、首振りと段部逃げ確認"),
        ("608", "NTN 608ZZ 8×22×7", 8, "座と内輪の出代を測定"),
        ("collar", "8×12×4 金属カラー", 4, "実測内輪間距離で選択"),
        ("shim05", "岩田 RF008012050", 8, "内外各1。選択シム別途"),
        ("shim10", "岩田 RF008012100", 4, "外側のみ"),
        (
            "axle",
            "六角M8×50 半ねじ＋緩み止めナット＋8.4×16×1.6",
            4,
            "内輪を平滑部で受ける。座金はナット下のみ",
        ),
        ("foot", "NOK RE4008A5", 4, "試験候補。滑り・摩耗・沈み込み確認"),
        ("foot_seat", "6.4×20×3 座＋M6×12.7熱圧入インサート", 4, "下穴Ø8仮。ねじ突出15、座で3逃がす"),
        ("dowel", "平行ピン Ø4×10", 36, "各軸3。はめ合い・挿入深さ実測"),
        ("M4_16", "六角穴付M4×16＋Ø8 t0.8座金", 48, "HAA・HFE"),
        (
            "M4_14",
            "東工舎 SSS ボタンM4×14＋Ø8 t0.8座金",
            24,
            "KFE。M02座ぐり深さ3.3、頭高上限2.75。首下Rと強度を確認",
        ),
        ("case", "ボタンM3×10", 108, "固定フランジ3面。実効ねじ深さ照合"),
        ("HFE_lock", "六角穴付M3×10＋Ø6 t0.5座金", 16, "M01大腿側"),
        ("HAA_lock", "六角穴付M3×16＋Ø6 t0.5座金", 16, "M01隔壁側"),
        ("bridge_end", "六角穴付M3×45＋熱圧入M3×5.7", 8, "ブリッジ端の2本。造形下穴Ø4.0"),
        ("bridge_inner", "六角穴付M3×50＋ナット＋Ø7 t0.5座金", 16, "ブリッジ中央の4本"),
        ("XT", "AMASS XT30(2+2)-F.G.B", 24, "端末を含む。16 AWGとCAN。嵌合・通過電流要確認"),
        ("can_end", "Hub用CAN相手端・ツイストペア・終端候補", 4, "CAN5/1/2/4。内蔵終端の有無と極性照合"),
        ("IMU", "BNO085 #4754＋W17", 1, "座標・穴径・I²C信頼性確認"),
        ("hub_mount", "M3×6＋M3インサート L5.7", 4, "Hub。デッキの下穴Ø4は仮寸法"),
        ("pi_mount", "Harwin R25-1001602＋M2.5×10・M2.5×5", 4,
         "PD1・Pi共締め。両メス16 mm、二面5。下から10、上から5。USB-Cの芯間17.6を確認"),
        ("imu_mount", "M2.5×5＋M2.5インサート L4", 4, "IMU。デッキの下穴Ø3.6は仮寸法"),
        ("hfs", f"ミスミ {b.rail_code}", rails, "20×20、両端M5タップ深さ15。4本の長さと端面を照合"),
        ("end_fix", "ボタンM5×16＋旧JIS平座金5.5×12×0.8", rails * 2,
         f"隔壁外面から各4本。ねじ込み{b.end_engagement:g}、頭の高さ2.75以内"),
        ("slot5", "ミスミ HNTJ5-5", rails, "各1個先入れ。上2本は上溝、下2本は下溝。端面から118 mm"),
        ("join_fix", "ボタンM5×12＋平座金5.3×10×1", rails, "中央の段を2枚重ねて固定。座金と溝底の余裕を確認"),
        ("deck_fix", "六角穴付M3×25＋M3インサート L5.7", edges - 1, "右前を除くデッキの側面。頭径5.5、下穴Ø4は仮寸法"),
        ("deck_fix_short", "六角穴付M3×22＋M3インサート L3.5", 1, "右前のみ。PD1の端面を避け、ねじの出代と保持力を確認"),
        ("pdb_insert", "M3インサート L3.5", inserts, "上部のPDB1受け。座厚3.55、下穴Ø4は仮寸法。保持力・温度・絶縁を確認"),
        (
            "pack",
            (
                f"{battery.MODEL} 10S1P {battery.AH:g} Ah {battery.LISTED_A} A "
                f"{battery.LISTED_SIZE}仕様の保護付き完成品候補"
            ),
            1,
            f"発注保留。{battery.LIMIT_SIZE}以内。BMS・主ヒューズFMAIN（0463020.ER 20 A候補）・出力停止機能を含む。メーカーで保護協調を確認",
        ),
        (
            "charger", "パックメーカー指定10S Li-ion CC/CV充電器", 1,
            f"上限{battery.FULL_V:.1f} V・{battery.CHARGE_A} Aを想定。機体から外して扱う。機上充電回路なし",
        ),
        ("belt", "幅18×厚1.5 長さ調整ベルト＋バックル", 2, "電池とトレーを床下で支持。緩み・摩耗・片側脱落はダミーで評価"),
        ("edge", "18×50×1 側面保護パッド", 4, "電池に合わせて調整"),
        (
            "W10", "Anderson Power PP15/45 FP 1327FP＋1327G6FP＋110G16",
            2, "電池側と機体側。赤が上、黒が下。電池側は完成ハーネスに含める。抜去時の絶縁キャップ・保持具を併用",
        ),
        ("W10_crimp", "Anderson Power 1331 銀めっき", 4, "両側各2。12 AWG、圧着工具は電池側と機体側で統一"),
        (
            "W10_seal", "Ø14分割保護縁・絶縁キャップ2個・引留め",
            1, "W10_inは端末処理前にボディの床へ通す。挿抜は電池出力停止・残電圧確認後のみ",
        ),
        (
            "PWR1", "PWR1 Rev 0.5 主回路・保護・監視一式",
            1, "基板1枚・部品208点はelectronics/PWR1/bom.csv。K1～K3、F1～7、12 V・5 V、監視、ISP込み",
        ),
        ("pwr_post", "絶縁M3両メスL6＋上M3×4", 6, "PWR1。両端のねじ先間隔・基板絶縁と衝撃強度確認"),
        ("pwr_floor", "M3×6", 6, "ボディの床t4からPWR1支柱へ。X=−78、+22、+82"),
        ("stop", "オムロン A165E-S-02＋A16Z-5070", 1, "W16。2NC。2回路を別々に導通確認。端子絶縁"),
        ("button", f"NKK {radiator.BUTTON_MODEL}", 2, "START・RESET共通の代替候補。金接点、はんだ端子。W18で押下時に2–1が導通。実機未確認"),
        ("reset", f"NKK {radiator.BUTTON_CAPS['reset']} 黒", 1, "RESET用ねじ込みキャップ Ø10。押ボタン本体は別手配"),
        ("start", f"NKK {radiator.BUTTON_CAPS['start']} 緑", 1, "START用ねじ込みキャップ Ø10。押ボタン本体は別手配"),
        ("ring", f"NKK {radiator.BUTTON_RING} 回り止め", 2, "S4用の別売品。主穴Ø6.5とキー穴Ø2.2の中心間6.5 mm"),
        ("hot_ntc", "SEMITEC 103JT-025＋絶縁接着材", 1, "W18。10 kΩ、B3435。放熱板中央に絶縁して密着"),
        (
            "feed_link", "AMASS XT30U-F.G.Y＋XT30U-M.G.Y（2極）・絶縁スリーブ・保持帯・絶縁パッド",
            4, "XT1～4。下段F・中段M。16 AWG。幅2.5の結束帯でボディの端壁に引留め。機器側も発電に注意",
        ),
        ("W12_aux", "JST VHR-2N＋SVH-21T-P1.1 ×2", 1, "PWR1 J7側だけ。相手側はPDB1のBOMに計上"),
        ("XH", "JST XHP-4 / XHP-7 / XHP-6 各1個", 1, "PWR1 J8 / J9 / J10用"),
        ("XH_crimp", "JST SXH-001T-P0.6", 15, "4＋7＋4極。J10の3・4は空き。24 AWG、被覆径を照合"),
        ("stop_link", "JST SMP-04V-BC＋SMR-04V-B", 1, "W16。上蓋の2NC。電源側をソケットとする"),
        ("panel_link", "JST SMP-03V-BC＋SMR-03V-B", 1, "W18。SM3.1は1本圧着、25 mm先で共通線を絶縁分岐。NTCは放熱板に残す"),
        ("SM_crimp", "JST SHF-001T-0.8BS＋SYM-001T-P0.6", 7, "両側一対。SMPにソケット、SMRにピン"),
        ("SM_tie", "幅2.5 mm 耐熱結束バンド＋絶縁台座", 2, "放熱板の長穴対。SM嵌合ロックを塞がない"),
        ("W19", "W17・W19共用 Molex 90142-0040", 1, "Pi 2×20。逆挿し防止表示。2・4・6・9番は空き"),
        ("gpio_crimp", "Molex 90119-0109", 8, "W17・W19各4個。Piの5 V給電には使わない"),
        ("Pi", "Raspberry Pi 5＋Active Cooler＋microSD", 1, "PD1のUSB-C専用。PD契約・放熱と低電圧履歴を確認"),
        ("PD1", "Yahboom YB-MPP01-V1.0＋付属U字USB-Cブリッジ", 1,
         "W13の12 VをKF301へ。Pi 5直下。5 V 5 Aは目標。基板版・ピッチ・保持と連続負荷を実測"),
        ("Hub", "RobStride USB-CAN HUB V03", 1, "OS側物理ポートとコネクタを照合"),
        (
            "PDB1",
            "PDB1 Rev 0.6 4分岐・放電制御・絶縁12 V 一式",
            1,
            "専用基板・実装品・W12/W13はelectronics/PDB1/bom.csv。電装設計を参照",
        ),
        ("W14", "ICONSHOP IC-TOP1", 1, "USB 2.0 A→C 両端L字。端子部を除く約150 mm。干渉・通信・逆給電を確認"),
        (
            "branch", "各脚の給電・CAN分岐・抵抗ハーネス固定一式",
            4, "ヒューズはPWR1実装。両基板直付け線を引留め、露出端絶縁、被覆兼用チューブと識別表示",
        ),
        ("W11", "Vishay LPS0300H4R70JB", 1, "予備充電専用。4.7 Ω ±5%。PWR1 J2へ"),
        ("RD", "Vishay LPS0300H2R00FB", 4, "各脚の放電専用。2 Ω ±1%。PDB1 Jx03へ。W11との取り違え防止"),
        ("TS", "Sensata / Airpax 67L060", 5, "常閉、60 °C ±5 °Cで開放。抵抗下に熱伝導性絶縁接着材で固定。端子に絶縁スリーブ"),
        ("hot_fix", "M4×25 8.8＋接触座金＋裏ナット", 10, "LPS固定用。端子用とは別。板面と接触材の指定あり"),
        ("lug", "M4圧着丸端子・ボルト・絶縁ブーツ", 10, "RD用14 AWG×8、W11用16 AWG×2。ねじ込み上限・トルク・熱定格は実物照合"),
        (
            "shield",
            "絶縁ブッシュ・保護縁・熱伝導材・耐熱防振材",
            1,
            "側板の遊び、端子と放熱板の露出、開口全周を確認",
        ),
        ("stack", "M3六角片オスL32 雄6 二面5.5＋絶縁座Ø7 t1＋上8", 4, "取付座→絶縁座→PDB1→支柱→放熱板"),
        ("top", "M3両メスL45＋下8・上6", 4, "放熱板→ガード。耐熱品"),
        (
            "harness",
            "配線・端子保護・引留め・識別表示・絶縁分岐材",
            1,
            "wire_stock.csvは中心線と仮予長。W13の線はPDB1のBOM。圧着、導体径、電流・温度低減確認",
        ),
    ]


def purchase_rows():
    for key, spec, count, note in purchases():
        yield {"id": key, "spec": spec, "qty": count, "review": note}


def slot_plan():
    """Read the nut datums from the actual fixture placements, front to rear."""
    b = P.body
    rows = []
    for name, stack in assembly.units()["frame"].items():
        if not name.startswith("clamp_"):
            continue
        nut = stack.children[0]
        x, y, z = (round(v, 6) for v in stack.location.position)
        side = "left" if y > 0 else "right"
        layer = "upper" if z > 0 else "lower"
        face = "上面" if layer == "upper" else "下面"
        rows.append({
            "rail": f"{side}_{layer}_rail",
            "slot": face,
            "nut": nut.label,
            "from_front_mm": b.x_in - x,
            "x_mm": x,
            "y_mm": y,
            "z_mm": z,
            "fastener": name,
        })
    yield from sorted(rows, key=lambda r: (r["rail"], r["slot"], r["from_front_mm"]))


def route_points():
    for route in wiring.routes(a.Pose.stand(assembly.HEIGHT)):
        for i, (x, y, z) in enumerate(route.points):
            yield {"route": route.name, "n": i, "x_mm": x, "y_mm": y, "z_mm": z, "bundle_mm": route.diameter}


def save(folder):
    write_csv(folder / "purchases.csv", purchase_rows())
    write_csv(folder / "wire_stock.csv", wiring.stock())
    write_csv(folder / "terminations.csv", wiring.terminations())
    write_csv(folder / "routes.csv", route_points())
    write_csv(folder / "frame_slots.csv", slot_plan())
