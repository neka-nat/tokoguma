"""Bench operations, stock allocation and measurement fields for the unpowered FL."""

from collections import Counter

from tools.catalog import require


# Each physical item is issued once. Re-used parts are highlighted without re-counting them.
# Operation id, short name, instructions, selected part, visible group, actual consumption.
def operations(guide, stock, objects):
    r = guide["rod"]["points"]
    u = guide["inner"]["points"]
    rows = [
        (
            "inner",
            "内ヨークと大腿",
            "M02 M03",
            [
                (
                    "hip",
                    "内ヨークに2台を収める",
                    u[0],
                    "yoke_in",
                    "yoke_in M_HAA HAA_case_M3 M_HFE HFE_case_M3",
                    "motor:2 case:18 m3i:2",
                ),
                (
                    "shoe",
                    "大腿のくぼみにM01を固定",
                    u[1],
                    "HFE_shoe",
                    "thigh HFE_shoe HFE_M3",
                    "retainer:4 retainerW:4",
                ),
                (
                    "hfe",
                    "HFEの出力面と合わせる",
                    u[2],
                    "HFE_M4",
                    "M_HFE HFE_shoe HFE_M4 thigh",
                    "pin:3 hfe:6 m4w:6",
                ),
            ],
            "出力座の浮きやピンの底当たりがあれば中止。HAAの出力面と胴体の接続は別工程です。",
            6,
        ),
        (
            "outer",
            "外ヨークとクランク",
            "M02 M04",
            [
                (
                    "fin",
                    "放熱板の切欠きを上へ",
                    "平らな外ヨークにM04を重ね、切欠きを上の配線溝に向けます。KFE側の9穴とブリッジ側の6穴を合わせます。",
                    "KFE_fin",
                    "yoke_out KFE_fin",
                    "",
                ),
                (
                    "kfe",
                    "外ヨークにKFEを固定",
                    "内側からボタンM3×10を9本入れます。出力が内向きになることと、M04の密着を確認します。",
                    "M_KFE",
                    "yoke_out KFE_fin M_KFE KFE_case_M3",
                    "motor:1 case:9",
                ),
                (
                    "crank",
                    "クランクM02を取り付ける",
                    "Ø4×10のピン3本で位置を合わせ、座ぐり側から東工舎SSSボタンM4×14と外径8・厚さ0.8の座金を各6個入れます。",
                    "crank",
                    "M_KFE crank KFE_M4",
                    "pin:3 kfe:6 m4w:6",
                ),
            ],
            "M02の座ぐりは深さ3.3。頭と大腿の隙間、ねじの掛かり、ピン穴との残り肉厚を実測します。原寸図6の下段は8倍です。",
            6,
        ),
        (
            "rod",
            "ロッドとヨークの連結",
            "M05",
            [
                (
                    "stud",
                    "芯間180 mmに合わせる",
                    r[0],
                    "rod/stud",
                    "rod/stud rod/PHS6_A rod/PHS6_B",
                    "stud:1 m6n:2 endphs:2",
                ),
                (
                    "eye",
                    "先にクランク側の球を固定",
                    r[1],
                    "crank_pin",
                    "crank crank_pin crank_spacer rod/PHS6_A rod/stud",
                    "shoulder:1 spacer:1",
                ),
                (
                    "close",
                    "内外のヨークを合わせる",
                    r[2],
                    "bridge",
                    "yoke_in yoke_out KFE_fin bridge M_HFE M_KFE crank rod/stud rod/PHS6_A",
                    "end:2 middle:4 m3w:4 m3n:4",
                ),
            ],
            "両端とも右ねじ。片側を外して長さを調整。段付きねじの先端とM02の反対面に残る公称0.1 mmを実測します。曲げ・疲労と緩みは未検証です。",
            6,
        ),
        (
            "foot",
            "下腿と足先",
            "M05 M07",
            [
                (
                    "bush",
                    "外側からM03を入れる",
                    "左前脚には下腿Lを使います。レバー外側の六角座にM03を入れ、つばと樹脂の段差、空転の有無を確かめます。",
                    "lever_bush",
                    "shank lever_bush",
                    "",
                ),
                (
                    "lever",
                    "内側からロッド端を固定",
                    "段付きねじを内側から球、厚さ1.6の座金の順に通し、M03にねじ込みます。球の首振りとねじ先の干渉を確認します。",
                    "lever_pin",
                    "lever_pin rod/PHS6_B lever_spacer lever_bush shank",
                    "shoulder:1 spacer:1",
                ),
                (
                    "pad",
                    "インサートと足先を取り付ける",
                    "試験片で確かめたM6インサートを足先に入れます。下腿とゴムの間に厚さ3の座を挟みます。ねじの底付きを確認します。",
                    "foot/seat",
                    "shank foot/seat foot/rubber",
                    "m6i:1 seat:1 rubber:1",
                ),
            ],
            "下腿の背面を原寸図7に重ねて照合。M03のねじ入口は公称で樹脂面から0.1奥です。球の首振りを妨げる場合は中止します。",
            7,
        ),
        (
            "knee",
            "膝の軸受とシム",
            "M06",
            [
                (
                    "bearings",
                    "大腿の両側に軸受を入れる",
                    "608ZZを大腿の両側から入れ、内輪間に長さ4のカラーを収めます。内輪の出代と外輪の保持を確認します。",
                    "608_0",
                    "thigh 608_0 collar 608_1",
                    "608:2 collar:1",
                ),
                (
                    "shims",
                    "内輪の両側にシムを入れる",
                    "内側に0.5を1枚、外側に0.5と1.0を各1枚。軸受のシールドを避け、内輪だけを受けるようにします。",
                    "shim_outer_10",
                    "shim_inner 608_0 collar 608_1 shim_outer_05 shim_outer_10",
                    "shim05:2 shim10:1",
                ),
                (
                    "axle",
                    "内側から膝軸を通して仮締め",
                    "下腿の二股に大腿を収め、内側から六角M8×50半ねじを通します。外側のナットの下だけに外径16の平座金を入れ、仮締め前後で回転抵抗とガタを測ります。",
                    "axle",
                    "axle shank thigh shim_inner 608_0 collar 608_1 shim_outer_05 shim_outer_10",
                    "axle:1 axleW:1 axleN:1",
                ),
            ],
            "両内輪が滑らかな軸部に収まるか確認。頬を曲げないとガタが消えない、または外輪が動く場合は中止して座を見直します。",
            7,
        ),
    ]
    tally = Counter()
    out = []
    visited = set()
    for n, (key, title, checks, ops, caution, fit) in enumerate(rows, 1):
        ref = guide[key]
        require(ref["number"] == n and ref["pdf"].endswith(f"#page={n + 1}"), key + " drawing")
        tasks = []
        visible = []
        for ident, task, body, pick, items, amounts in ops:
            uses = {k: int(v) for k, v in (x.split(":") for x in amounts.split())}
            picks = ["FL/" + v for v in items.split()]
            require("FL/" + pick in picks and ident not in visited, ident + " selection")
            visited.add(ident)
            visible.extend(picks)
            tally.update(uses)
            tasks.append(
                {"id": ident, "title": task, "text": body, "pick": "FL/" + pick, "group": picks, "uses": uses}
            )
        out.append(
            {
                "id": key,
                "title": title,
                "checks": checks.split(),
                "tasks": tasks,
                "parts": list(dict.fromkeys(visible)),
                "warning": caution,
                "fit": fit,
                "number": n,
                "pdf": ref["pdf"],
                "image": ref["image"],
                "source": ref["points"],
            }
        )
    require({o["id"] for o in objects} == {k for g in out for k in g["parts"]}, "unassigned FL part")
    require(tally == Counter({item["id"]: item["qty"] for item in stock}), f"assembly consumption {tally}")
    return out


# Values are references for the part, not manufacturing limits. Never infer pass/fail.
FIELDS = {
    "M01": (
        "J04",
        "01で天井の垂れ、層の割れ、外壁厚と質量を記録。02で座、軸受とインサートを試します。M6の穴は深さも実測します。",
        [
            ("roof", "J04 天井の幅", 3),
            ("bore", "J03 軸受座の径", 22.05),
            ("small", "M3下穴の径", 4),
            ("large", "M6下穴の径", 8),
            ("m3depth", "J03 M3穴深さ", 8),
            ("m6depth", "J03 M6穴深さ", 14),
        ],
    ),
    "M02": (
        "FL/HFE_pin1",
        "HFEとKFEに各3本。番号はM01・M02の加工穴表のピン順です。穴底に突き当てて出代を決めず、面の密着とM04の浮きも確認します。",
        [
            ("pinL", "ピン全長", 10),
            ("stick", "出代", None),
            ("motorD", "モーター穴の深さ", 5.5),
            ("seatD", "受け穴の深さ", 5.4),
        ],
    ),
    "M03": (
        "FL/HFE_shoe",
        "大腿側のM01と座を測定。二面幅41.10は相手側の仕上げ目標です。浮きや割れがあればねじで引き込まずに中止します。",
        [("width", "M01 二面幅", 41), ("pocket", "座の二面幅", 41.1), ("plate", "M01 厚さ", 10.2)],
    ),
    "M04": (
        "FL/crank",
        "金属部品M02のピン穴と座ぐりが重なる部分を測定。平底と仮定した計算値と、工具先端を含む実測最小肉厚を区別します。",
        [
            ("thick", "M02 ハブ厚さ", 11.5),
            ("pinD", "ピン穴の深さ", 5.4),
            ("headD", "座ぐりの深さ", 3.3),
            ("wall", "実測最小肉厚", None),
        ],
    ),
    "M05": (
        "FL/rod/stud",
        "J02で締結前後の球の芯間を測り、各端のねじ込み量、球の向き、段付きねじの肩とM03の当たりを確認します。",
        [
            ("jig", "J02 ピン芯間", 180),
            ("before", "締結前の芯間", 180),
            ("after", "締結後の芯間", 180),
            ("left", "クランク側ねじ込み", 10),
            ("right", "下腿側ねじ込み", 10),
        ],
    ),
    "M06": (
        "FL/608_0",
        "内側から外側の順に測ります。頬の内幅、平滑部、シールドとの離隔、仮締め前後の回転抵抗と軸方向ガタも記録します。",
        [
            ("inner", "内側シム", 0.5),
            ("in608", "内側608 内輪幅", 7),
            ("collar", "カラー", 4),
            ("out608", "外側608 内輪幅", 7),
            ("outer05", "外側シム薄", 0.5),
            ("outer10", "外側シム厚", 1),
            ("gap", "頬の内幅", None),
        ],
    ),
    "M07": (
        "FL/foot/seat_3mm",
        "足先ゴム、座、ねじの底付きと保持を確認。荷重・沈み・滑り等、仮組みで評価できていない項目は未判定のまま残します。",
        [
            ("height", "足先ゴム高さ", 20),
            ("seat", "足先の座厚さ", 3),
            ("stud", "ねじの突出", 15),
            ("length", "膝軸から足先取付面", 167),
            ("pilot", "足先 M6下穴の径", 8),
            ("pilotDepth", "足先 M6穴深さ", 14),
        ],
    ),
}


def records(rows):
    out = []
    for k, (pick, msg, fields) in FIELDS.items():
        groups = ["HFE1", "HFE2", "HFE3", "KFE1", "KFE2", "KFE3"] if k == "M02" else [""]
        measures = [
            {"id": tag + ident, "title": name, "ref": nominal, "point": tag}
            for tag in groups
            for ident, name, nominal in fields
        ]
        out.append(
            {
                "code": k,
                "item": rows[k]["項目"],
                "hint": rows[k]["確認する情報"],
                "stage": rows[k]["工程"],
                "pick": pick,
                "how": msg,
                "fields": measures,
            }
        )
    return out


FAB = {
    "M01": (
        "HFEの出力座",
        "A6061-T6候補。外径46、二面幅41、厚さ10.2。PCD40のM3タップ4か所。ピン穴と座を現物に合わせます。",
        None,
    ),
    "M02": (
        "膝クランク",
        "A6061-T6候補。腕厚9、半径40。M5×0.8通し。Ø9座ぐりと平底穴の間は公称2.8。工具形状を含めて確認。",
        6,
    ),
    "M03": ("レバー受け", "鋼。二面幅14、つば厚3、Ø10×5.9。M5×0.8通し。六角座に収まるか確認。", 7),
    "M04": (
        "外ヨークの放熱板",
        "アルミ厚さ1。KFE用9穴とブリッジ用6穴。切欠きの向き、平面度、接触面と絶縁を確認。",
        8,
    ),
    "J02": (
        "ロッドの芯間治具",
        "アルミ厚さ8。別手配のØ6ピン2本に穴を合わせる。芯間180とピンの直角を実測。",
        None,
    ),
}
PRINT = {
    "J04": (
        "天井の試験片",
        "大腿と同じ向き。肩の斜面と幅3の天井を確認。空洞に支持材を入れず、垂れ・割れ・外壁厚を測ります。",
    ),
    "J03": (
        "はめ合い試験片",
        "M01、608、M03、M8通し穴とM3・M6インサートを照合。抜け・割れとボス肉厚を確認。横向きの穴は本体でも再確認。",
    ),
    "yoke_in_L": (
        "内ヨーク L",
        "左前はL。プレートからの支持材を除き、モーター座、ブリッジ両端の下穴、配線溝を確認。",
    ),
    "yoke_out": ("外ヨーク", "M04が当たる広い平面を下に。反りと、KFE・ブリッジの穴位置を照合。"),
    "thigh": ("大腿", "空洞は支持材なし。ブリム込みで初層を確認。M01のくぼみと608の座を照合。"),
    "shank_L": (
        "下腿 L",
        "背面を下に49.3°で配置済み。縮小・自動回転を避け、下腿の全長219とレバー穴Ø10.2を確認。",
    ),
}
