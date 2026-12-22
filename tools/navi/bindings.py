"""UI captions only. The archive owns placement membership, handedness, counts and guides."""

from tools.catalog import require


def caption(row, part):
    key = row["id"].split("/", 1)[1]
    scope, kind, code = row["scope"], row["kind"], row["partIds"][0]
    if kind == "component":
        return part["name"] + "  " + part["mpn"]
    if kind == "datum" and code in ("PWR1", "PDB1"):
        if key.endswith("_vent"):
            return key.removesuffix("_vent") + " 防爆弁の空間"
        if key.endswith("_mated"):
            return key.removesuffix("_mated") + " 嵌合位置"
        return key.split("/")[1] + " 直付け位置"
    if code in ("RD", "TS"):
        return part["name"] + " " + key
    if code == "feed_link":
        return "中継プラグ " + key
    if code == "pwr_post":
        return "下段の絶縁支柱とねじ"
    if code == "W10":
        return "電池コネクタ・" + ("機体側" if scope == "battery_mounts" else "電池側")
    if code == "hfs":
        return (
            "20角フレーム・" + ("左" if key.startswith("left") else "右") + ("上" if "upper" in key else "下")
        )
    if code == "motor":
        return key[2:] + " モーター"
    if code == "case":
        return key[:3] + " 固定ねじ " + str(row["quantities"]["case"]) + "本"
    if code in ("M4_14", "M4_16"):
        return key.split("_")[-2] + " のねじとピン"
    if key.startswith("rod/PHS6_"):
        return "ロッドエンド " + key[-1]
    return {
        "bridge": "ブリッジの締結具",
        "front_body": "共通ボディ・前",
        "rear_body": "共通ボディ・後",
        "pack": "候補パックの外形",
        "pack/pack_limit": "外形上限",
        "pack/output_control_area": "操作用の空間",
        "estop/space": "停止ボタンの必要空間",
        "reset": "RESET リセットボタン（黒）",
        "start": "START 起動ボタン（緑）",
    }.get(key, part["name"])


def resolver(data, *, module=False):
    by_id = {p["id"]: p for p in data["parts"]}
    scopes = data["scopes"]
    labels = {}
    for row in data["occurrences"]:
        if module and row["scope"] != "FL":
            continue
        title = caption(row, by_id[row["partIds"][0]])
        loc = scopes[row["scope"]]
        if row["scope"] == "frame" and "leg" in row:
            loc = scopes[row["leg"]] + "・隔壁"
        value = (row["id"], row["kind"], row["partIds"], row["stepIds"][0], title, loc)
        for leaf in row["geometry"]:
            # The loose-leg GLB has a new node order but retains CAD member names.
            key = (leaf["path"], None if module else leaf["node"])
            require(key not in labels, str(key))
            labels[key] = value

    def resolve(path, node):
        return labels[("/".join(path), None if module else node)]

    return resolve
