"""Preparation list for the navigator. Keep the original CAD segments and BOM intact."""

import re
from collections import Counter
from functools import partial

from tokoguma.onboard import pdb1
from tools.catalog import CONFIG, https, keyed, require, rows

# Names of catalog items select their existing sales links. A slash selects a
# specific variant, e.g. the pin or socket half of a mated pair. Other keys
# describe cable stock, services and unconfirmed leads in wire-sources.csv.
GPIO = "Molex 90142-0040（Pi共用）・90119-0109 ×4"
VH = "JST VHR-2N・SVH-21T-P1.1 ×2"
MOTOR = "AMASS XT30(2+2)-F.G.B"
PP = "PP15/45 FP 赤1327FP・黒1327G6FP・保持ピン110G16・1331 ×2"
PANEL = "SMR-03V-B（共用）"
SM3 = "SM3.1は1本だけ圧着。25 mm先の分岐CまでをRESET側に含め、STARTの共通線はCから取ります。"
CAN = "CANは撚り対線。＋・−・H・Lは信号名です。RS02の付属線は長さ・両端・16/24 AWG・極性・終端と可動時の余裕を照合します。"
FEED = "2極の上下段中継。黒のモーター用4極と区別し、極性・絶縁・引留めを照合します。"
PI = "Piの番号は物理ピン。40極ハウジングはW17・W19で1個を共用します。2・4・6・9番は空けます。"


def sources(root, catalog):
    result = keyed(rows(root / CONFIG / "wire-sources.csv"))
    for k, v in result.items():
        https(v["url"])
        require(k not in catalog and all(v.values()), f"{k}: wiring reference")
    return result


def schedules():
    """Connector halves are specified in the direction of terminations.csv."""

    def item(
        key,
        title,
        left,
        right,
        parts,
        refs,
        note,
        *,
        how="自作・外注",
        page=7,
        candidate="",
        leg="",
        excluded="",
    ):
        return {
            "id": key,
            "title": title,
            "left": left,
            "right": right,
            "parts": parts.split(),
            "sources": refs.split(),
            "note": note,
            "how": how,
            "page": page,
            "candidate": candidate,
            "leg": leg,
            "excluded": excluded,
        }

    yield item(
        "W14_USB",
        "Pi と CANハブ",
        "USB-A プラグ",
        "USB-C プラグ",
        "W14 Pi Hub",
        "W14",
        "両端L型のUSB 2.0 データ通信対応品。下側Aから左へ、ハブ側は右へ。充電専用は不可。プラグの長さ・曲げ・余りと逆給電の有無を確認します。",
        how="完成品候補",
        candidate="ICONSHOP IC-TOP1　約150 mm × 1本・端子部を除く",
        excluded="完成品",
    )
    yield item(
        "W12",
        "制御電源",
        VH,
        VH,
        "W12_aux PWR1/J7 PDB1/J1",
        "vhLead vh22 W12_aux pdbEdge pdbEdgeShop",
        "両端でハウジング2個、端子4個。J7側は本体購入表、J1側はPDB1のBOMに含みます。"
        "圧着済み線なら端子を重ねて手配しません。被覆外径1.7～3.0 mm。PDB1のH9に保護縁を付け、R312との隙間を確認。",
        how="圧着済み候補",
        candidate="300 mm × 2本・線径と端子を要照合",
    )
    yield item(
        "W13",
        "PD1への絶縁12 V",
        "WAGO 2060-452/998-404・押しボタン式",
        "Yahboom PD1・KF301-2P ねじ式",
        "PDB1/J2 PD1 Pi",
        "pd20 PD1 pdHeader pdBuy pdProtocol pdbEdge pdbEdgeShop",
        "PDB1 Rev 0.6専用。赤1番を＋、黒2番を−へ。PiのGPIOに12 Vを接続しません。"
        "無通電でPD1を先に結線し、保護縁を付けたH10に通して現物合わせ。下段でW17を避け、余長は上段で＋X側へ緩く回し、C206から離す。J2は8 mmむき、ねじ側は実端子の指定に従い、予備はんだをしません。"
        "Piは付属のU字USB-Cブリッジからのみ給電。活線挿抜・並列給電は禁止。5 A常用は未検証。",
        how="切出し・端末処理",
        page=9,
        candidate="UL1007 20 AWG　赤・黒各150±5 mm",
    )
    yield item(
        "W17_IMU",
        "IMU・I²C",
        GPIO,
        "BNO085 #4754 端末未確定",
        "Pi IMU W19 gpio_crimp",
        "signal24 W19 gpio_crimp IMU",
        PI
        + "被覆外径1.02～1.47 mm。IMU側はVIN・GND・SDA・SCLの位置と実装方法を実物で照合。"
        "Piの1・3・5・25番を使い、IMUまでの引き回しと余裕を確認します。"
        "STEMMA QT両端品は共用のPiハウジングに直接入りません。",
    )
    yield item(
        "W19",
        "Pi 監視・応答",
        GPIO,
        "JST XHP-6・SXH-001T-P0.6 ×4",
        "W19 Pi gpio_crimp PWR1/J10 XH XH_crimp",
        "signal24 xhJob XH/XHP-6 XH_crimp W19 gpio_crimp",
        PI
        + "W19はデッキ穴の＋Y側を通しUSB-Cプラグを避けます。J10の1・2・5・6番を使い、3・4番は空けます。共通の被覆外径は1.02～1.47 mm。",
    )
    yield item(
        "W16",
        "停止・本体側",
        "JST XHP-4・SXH-001T-P0.6 ×4",
        "SMP-04V-BC・SHF-001T-0.8BS ×4",
        "PWR1/J8 XH XH_crimp stop_link SM_crimp stop",
        "signal24 xhJob smpJob XH/XHP-4 XH_crimp stop_link/SMP-04V-BC SM_crimp/SHF-001T-0.8BS SM_crimp/SM",
        "SM4の本体側はソケット。被覆外径1.2～1.8 mm。上蓋のW16_stopと着脱します。",
    )
    yield item(
        "W16_stop",
        "停止・上蓋側",
        "SMR-04V-B・SYM-001T-P0.6 ×4",
        "A165E-S-02 常閉2回路",
        "stop_link SM_crimp stop",
        "signal24 smrJob stop_link/SMR-04V-B SM_crimp/SYM-001T-P0.6 SM_crimp/SM",
        "SM4の上蓋側はピン。2回路を独立させ、端子を個別に絶縁。停止・復帰時の各接点を無通電で照合します。",
    )
    yield item(
        "W18",
        "操作・温度監視",
        "JST XHP-7・SXH-001T-P0.6 ×7",
        "1～3番はSMP-03V-BC・SHF-001T-0.8BS ×3、4～7番は絶縁接続",
        "PWR1/J9 XH XH_crimp panel_link SM_crimp reset start hot_ntc TS",
        "signal24 heat24 xhJob smpJob XH/XHP-7 XH_crimp panel_link/SMP-03V-BC SM_crimp/SHF-001T-0.8BS SM_crimp/SM",
        "SM3は本体側がソケット。4・5番をNTCへ、6・7番を放熱板裏の常閉ループへ。高温部は線材の耐熱性を確認。",
    )
    for name, number, color in (("reset", 2, "黒"), ("start", 3, "緑")):
        pins = "1・2番" if number == 2 else "3番と分岐C"
        yield item(
            "W18_" + name,
            f"{name.upper()}・{color}",
            f"{PANEL} {pins}・SYM-001T-P0.6 ×{4 - number}",
            "NKK MBN15SS4G01 はんだ端子",
            f"{name} button panel_link SM_crimp",
            "signal24 smrJob panel_link/SMR-03V-B SM_crimp/SYM-001T-P0.6 SM_crimp/SM",
            SM3 + " 2はCOM、1はNO、3は絶縁。押したときだけ2–1が導通するか確認します。",
        )
    yield item(
        "W18_ntc",
        "放熱板・温度センサー",
        "H・Rで絶縁接続",
        "103JT-025 リード",
        "hot_ntc",
        "heat24 hot_ntc",
        "J9の4・5番から板上面のNTCへ。耐熱線と絶縁接着材を選定します。",
    )
    for letter in "ABCDEF":
        yield item(
            "TS_" + letter,
            "放熱板・常閉ループ",
            "分岐Tで絶縁接続" if letter == "A" else "67L060 リード",
            "分岐0で絶縁接続" if letter == "F" else "67L060 リード",
            "TS",
            "heat24 TS",
            "J9.6 → TS1 → TS2 → TS5 → TS3 → TS4 → J9.7 の直列回路。"
            "耐熱線を使い、リードを個別に絶縁。常温時の導通と板との絶縁を照合します。",
            page=8,
        )
    yield item(
        "W10_pack",
        "保護付き電池の出力",
        "電池メーカーで端末処理",
        PP,
        "pack W10 W10_crimp",
        "W10/FP",
        "電池側は切断・加工しません。参考長は発注寸法にせず、出口・曲げ・引留め・端子位置を納入図で照合。"
        "パックの手配と通電は保留です。",
        how="電池メーカー",
        excluded="電池メーカー",
    )
    yield item(
        "W10_in",
        "電池入力・機体側",
        PP,
        "PWR1 直付け",
        "W10 W10_crimp W10_seal PWR1",
        "power12 W10 W10_crimp",
        "FP-Bは上が赤、下が黒。端末処理の前に床のØ14へ通します。電池側の部品はメーカー手配分と分けます。",
    )
    yield item(
        "W11",
        "予備充電抵抗",
        "PWR1 直付け",
        "16 AWG用 M4丸端子 ×2",
        "W11 lug PWR1",
        "power16 lug16",
        "4.7 ΩのPRE・BUS。どちらもGNDではありません。抵抗の固定穴と電極を区別し、ブーツで絶縁します。",
    )

    for leg, n in (("FL", 1), ("FR", 2), ("RL", 4), ("RR", 3)):
        leg_item = partial(item, page=5 if leg.startswith("F") else 6, leg=leg)

        yield leg_item(
            f"feed_M{n}",
            "給電・下段",
            "PWR1 直付け",
            "AMASS XT30U-F.G.Y",
            "PWR1 feed_link branch",
            "xtLead power16 feedF feed_link/XT30U-F.G.Y feed_link/XT30U",
            FEED,
            how="加工用候補",
            candidate="600 mm・上下共用1本、型番要照合",
        )
        yield leg_item(
            f"feed_M{n}_top",
            "給電・中段",
            "AMASS XT30U-M.G.Y",
            "PDB1 直付け",
            "feed_link PDB1 branch",
            "xtLead power16 feedM feed_link/XT30U-M.G.Y feed_link/XT30U",
            FEED,
            how="加工用候補",
            candidate="600 mm・上下共用1本、型番要照合",
        )
        yield leg_item(
            f"W1P_{leg}",
            "HAAへ・電源",
            "PDB1 直付け",
            MOTOR + "（W1Cと共用）",
            "PDB1 XT branch motor",
            "motor power16 XT",
            "W1Cと同じ4極に収めます。" + CAN,
            how="付属線を照合",
            candidate="RS02本体に1本付属・長さ未確認",
        )
        yield leg_item(
            f"W1C_{leg}",
            "HAAへ・CAN",
            "Hub V03 2.54 mm・3極（型番未確定）",
            MOTOR + "（W1Pと共用）",
            "Hub can_end XT branch motor",
            "motor pair24 XT Hub",
            "W1Pと同じ4極に収めます。Hub側はH・Lの2本を計上。相手品番・ピン順・3極目の扱いと終端は実機で照合。"
            + CAN,
            how="付属線を照合",
            candidate="RS02本体に1本付属・長さ未確認",
        )
        for seq, title in ((2, "HAA → HFE"), (3, "HFE → KFE")):
            yield leg_item(
                f"W{seq}_{leg}",
                title,
                MOTOR,
                MOTOR,
                "XT motor branch",
                "motor power16 pair24 XT",
                "両端ともF側。" + CAN,
                how="付属線を照合",
                candidate="RS02本体に1本付属・長さ未確認",
            )
        yield leg_item(
            f"RD{n}",
            "回生抵抗",
            "PDB1 直付け",
            "14 AWG用 M4丸端子 ×2",
            "PDB1 RD lug",
            "power14 lug14",
            f"2 ΩのL{n}・SW{n}。SW{n}はGNDではありません。耐熱・ブーツと引留めを照合します。",
        )


def joins(key, segments):
    """A W1 fork changes the sheath only. Join by pin, never by row order."""
    part = segments[key]
    a, b = part["start"], part["end"]
    result = {
        "routes": [key],
        "start": a,
        "end": b,
        "mm": int(part["mm"]),
        "ends": part["ends"],
    }
    if not key.startswith(("W1P_", "W1C_")):
        return result

    leg = key.split("_")[1]
    trunk = segments["W1_" + leg]
    mid, end = trunk["start"], trunk["end"]
    require(mid == b == f"split_{leg}", f"{key}: split")
    pairs = []
    for signal, pin, via, awg in part["ends"]:
        match = [
            dest
            for s, src, dest, size in trunk["ends"]
            if (s, src, size) == (signal, via, awg)
        ]
        require(len(match) == 1, f"{key}: split pin {via}")
        pairs.append([signal, pin, match[0], awg])
    result["routes"].append(trunk["name"])
    result.update(end=end, mm=result["mm"] + int(trunk["mm"]), ends=pairs)
    return result


def placement(end):
    """Match each physical end to its own CAD occurrence, even for repeated parts."""
    if end.startswith(("PWR1 ", "PDB1 ")):
        prefix = "power/" if end.startswith("PWR1") else "electronics/"
        return prefix + end.replace(" ", "/")
    if end.startswith("Pi "):
        return "frame/Pi"
    if end.startswith(("Hub ", "CAN")):
        return "frame/Hub"
    if re.fullmatch(r"[FR][LR]_(HAA|HFE|KFE)_[AB]", end):
        leg, motor, _ = end.split("_")
        return f"{leg}/M_{motor}"
    if re.fullmatch(r"XT[1-4] [FM]", end):
        return ("power/" if end.endswith("F") else "electronics/") + end.replace(
            " ", "_"
        )
    if end.endswith(" lugs"):
        return "radiator/" + end.split()[0]
    if re.fullmatch(r"TS[1-5]\.[AB]", end):
        return "radiator/" + end.split(".")[0]
    return {
        "PD1 KF301": "frame/PD1",
        "IMU": "frame/IMU",
        "A165E 2NC": "cover/estop",
        "SM4": "radiator/stop_link",
        "SM3": "radiator/panel_link",
        "SM3 + NTC + TS": "radiator/panel_link",
        "RESET NO": "cover/reset",
        "START NO": "cover/start",
        "103JT-025": "radiator/hot_ntc",
        "PP-FP pack": "cassette/pack_plug",
        "Pack + integral protection": "cassette/pack",
        "PP-FP machine": "battery_mounts/dock",
        "NTC split": "",
        "splice.T": "",
        "splice.0": "",
    }[end]


def stock_type(key, end):
    signal, pin, _, awg = end
    if signal.startswith("CAN_"):
        return "pair24"
    if (
        key.startswith("TS_")
        or key == "W18_ntc"
        or pin in ("J9.4", "J9.5", "J9.6", "J9.7")
    ):
        return "heat24"
    return {
        "12": "power12",
        "14": "power14",
        "16": "power16",
        "20": "pd20",
        "22": "vh22",
        "24": "signal24",
    }[awg]


def materials(items):
    """Single wires are measured separately. Each CAN pair uses one cable length."""
    distances, quantities = Counter(), Counter()
    for item in items:
        if item["excluded"]:
            continue
        pairs = [e for e in item["ends"] if e[0].startswith("CAN_")]
        if pairs:
            require(
                sorted((e[0], e[3]) for e in pairs)
                == [("CAN_H", "24"), ("CAN_L", "24")],
                f"{item['id']}: CAN pair",
            )
        for end, stock in zip(item["ends"], item["stock"], strict=True):
            signal, _, _, awg = end
            require(
                stock in item["sources"] and stock.endswith(awg),
                f"{item['id']}: cable stock",
            )
            if signal == "CAN_L":
                continue
            distances[stock] += item["mm"]
            quantities[stock] += 1
    order = ("power12", "power14", "power16", "pd20", "vh22", "signal24", "heat24", "pair24")
    require(distances.keys() == set(order), "wire stock categories")
    return [
        {
            "source": k,
            "awg": k[-2:],
            "pair": k == "pair24",
            "mm": distances[k],
            "qty": quantities[k],
        }
        for k in order
    ]


def w13_estimates(supply, pins):
    """Join audited estimates to the same J2/PD1 positions used by the wiring view."""
    result = []
    minimum = int(supply["mm"]) - pdb1.W13_TOL_MM
    for n, (row, (pin, label), end) in enumerate(zip(pins, pdb1.W13_PINS, supply["ends"], strict=True), 1):
        path, extra, total = (float(row[k]) for k in ("path_mm", "extra_mm", "with_extra_mm"))
        require(
            (int(row["J2"]), row["PD1_KF301"], row["label"]) == (n, pin, label)
            and end[1:3] == [f"PDB1.J2.{n}", f"PD1.{pin}"],
            f"W13 J2.{n}: pin identity",
        )
        require(
            int(row["lead_min_mm"]) == minimum and extra == supply["extraMm"] and path > 0
            and abs(path + extra - total) < 1e-6 and total <= minimum
            and abs(minimum - total - float(row["reference_margin_mm"])) < 1e-6,
            f"W13 J2.{n}: path estimate",
        )
        result.append(round(total, 1))
    return result


def build(root, catalog, occurrences):
    """Expand the stock schedule into complete leads without creating new BOM items."""
    segments = {c["name"]: c for c in catalog.values() if c["kind"] == "route"}
    extra = sources(root, catalog)
    sources_used = {}
    items = list(schedules())
    by_id = keyed(items)
    by_id["W13"]["markers"] = [label for _, label in pdb1.W13_PINS]
    by_id["W13"]["toleranceMm"] = pdb1.W13_TOL_MM
    coverage = Counter()
    for item in items:
        key = item["id"]
        require(set(item["parts"]) <= catalog.keys(), f"{key}: harness parts")
        item.update(joins(key, segments))
        item["stock"] = (
            [] if item["excluded"] else [stock_type(key, end) for end in item["ends"]]
        )
        item["places"] = {
            s: place for s in (item["start"], item["end"]) if (place := placement(s))
        }
        if "W19" in item["parts"]:
            item["places"]["共用40極"] = "frame/Pi_socket"
        require(set(item["places"].values()) <= occurrences, f"{key}: wiring placement")
        for route in item["routes"]:
            for signal, start, end, awg in item["ends"]:
                coverage[route, signal, end if route != key else start, awg] += 1
        for spec in item["sources"]:
            if spec in sources_used:
                continue
            if spec in extra:
                sources_used[spec] = [extra[spec]]
                continue
            code, _, variant = spec.partition("/")
            picks = [
                link
                for link in catalog[code]["links"]
                if not variant or link["label"].split(" · ")[-1] == variant
            ]
            require(
                picks and (not variant or len(picks) == 1), f"{key}: sourcing {spec}"
            )
            sources_used[spec] = picks
    expected = Counter(
        (k, sig, dest if k.startswith("W1_") else pin, awg)
        for k, c in segments.items()
        for sig, pin, dest, awg in c["ends"]
    )
    require(
        coverage == expected and all(n == 1 for n in expected.values()),
        "wiring coverage",
    )
    require(extra.keys() <= sources_used.keys(), "unused wiring source")
    require(
        by_id["W12"]["mm"] <= 300 and by_id["W13"]["mm"] == pdb1.W13_LEAD_MM and by_id["W14_USB"]["mm"] == 150,
        "review cable lengths",
    )
    for n in range(1, 5):
        key = f"feed_M{n}"
        require(
            by_id[key]["mm"] + by_id[key + "_top"]["mm"] <= 600,
            f"{key}: extension length",
        )
    check_bom(root, catalog, segments)
    return {"items": items, "sources": sources_used, "totals": materials(items)}


def check_bom(root, catalog, segments):
    """Cross-check both board ends and the shared crimp contacts counted by two BOMs."""
    harness = keyed(
        (r for r in rows(root / "electronics/PDB1/bom.csv") if r["scope"] == "harness"),
        "ref",
    )
    require(
        {key: (row["mpn"], int(row["qty"])) for key, row in harness.items()}
        == {
            "W12": ("VHR-2N", 1), "W12_contacts": ("SVH-21T-P1.1", 2),
            "W13": ("AWG20", 2),
        },
        "PDB1 harness BOM",
    )
    headers = {
        "PWR1/J7": "B2P-VH-FB-B(LF)(SN)",
        "PDB1/J1": "B2P-VH-FB-B(LF)(SN)",
        "PDB1/J2": "2060-452/998-404",
        "PWR1/J8": "B4B-XH-A(LF)(SN)",
        "PWR1/J9": "B7B-XH-A(LF)(SN)",
        "PWR1/J10": "B6B-XH-A(LF)(SN)",
    }
    for code, mpn in headers.items():
        require(catalog[code]["mpn"] == mpn, f"{code}: review harness end")
    for code, identifiers in {
        "W12_aux": "VHR-2N SVH-21T-P1.1",
        "W19": "90142-0040",
        "PD1": "YB-MPP01-V1.0",
        "W14": "IC-TOP1",
        "gpio_crimp": "90119-0109",
        "XH": "XHP-4 XHP-7 XHP-6",
        "XH_crimp": "SXH-001T-P0.6",
        "panel_link": "SMP-03V-BC SMR-03V-B",
        "stop_link": "SMP-04V-BC SMR-04V-B",
        "SM_crimp": "SHF-001T-0.8BS SYM-001T-P0.6",
        "XT": MOTOR,
        "motor": "RS02",
        "feed_link": "XT30U-F.G.Y XT30U-M.G.Y",
        "W10": "1327FP 1327G6FP 110G16",
        "W10_crimp": "1331",
        "button": "MBN15SS4G01",
        "TS": "67L060",
        "hot_ntc": "103JT-025",
    }.items():
        require(
            all(i in catalog[code]["spec"] for i in identifiers.split()),
            f"{code}: wiring model",
        )
    counts = Counter()
    for route in segments.values():
        for _, pin, dest, _ in route["ends"]:
            for end in (pin, dest):
                counts[end.split("~")[0].rsplit(".", 1)[0]] += 1
    for code, qty in {
        # Pi.A belongs to USB. W13 terminates at PD1.
        "gpio_crimp": counts["Pi"] - 1,
        "XH_crimp": counts["J8"] + counts["J9"] + counts["J10"],
        "SM_crimp": (counts["SM3"] + counts["SM4"]) / 2,
        "W10_crimp": counts["FP-A"] + counts["FP-B"],
        "lug": counts["W11"] + sum(counts[f"RD{n}"] for n in range(1, 5)),
        "W12_aux": counts["J7"] / 2,
        "W19": 1,
        "XT": 24,
        "feed_link": 4,
        "panel_link": 1,
        "stop_link": 1,
        "can_end": 4,
        "W14": 1,
        "PD1": 1,
        "motor": 12,
        "XH": 1,
        "W10": 2,
        "TS": 5,
    }.items():
        require(qty == catalog[code]["qty"], f"{code}: wiring vs purchase count")
    require(
        counts["PDB1.J1"] == counts["J7"] == int(harness["W12_contacts"]["qty"]),
        "VH count",
    )
    require(
        counts["PDB1.J2"] == counts["PD1"] == int(harness["W13"]["qty"])
        and segments["W13"]["ends"] == [
            [label, f"PDB1.J2.{n}", f"PD1.{pin}", "20"]
            for n, (pin, label) in enumerate(pdb1.W13_PINS, 1)
        ],
        "W13 leads and PD1 inputs",
    )
    require(
        {pin for r in segments.values() for e in r["ends"] for pin in e[1:3] if pin.startswith("Pi.")}
        == {"Pi.A", "Pi.1", "Pi.3", "Pi.5", "Pi.25", "Pi.16", "Pi.14", "Pi.17", "Pi.18"},
        "Pi pins must be reserved for W14, W17 and W19",
    )
    require(
        [e[2] for e in segments["W19"]["ends"]] == ["J10.1", "J10.2", "J10.5", "J10.6"],
        "J10 pins",
    )
    require(
        segments["W18_reset"]["ends"][0][1] == "SM3.1~splice.C"
        and segments["W18_start"]["ends"][0][1] == "splice.C",
        "panel splice",
    )
