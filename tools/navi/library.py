"""Explicit document labels for the review kit. Unclassified groups must be reviewed."""

from csv import reader
from pathlib import Path

from tools.catalog import CAD, require

CALC = {
    "姿勢・駆動": {
        "mass": "部品ごとの質量仮定",
        "drive": "トルクと回転数",
        "peaks": "ピーク荷重",
        "tripod": "三脚支持の荷重",
        "holding": "姿勢の保持",
    },
    "電池・給電": {
        "pack_load_line": "電池の負荷線",
        "pack_window": "電圧判定範囲",
        "pack_hold_up": "遮断後の電圧保持",
        "supply": "給電と電力収支",
        "sag": "電圧降下",
        "W13_drop": "W13の電圧降下",
        "W13_pins": "W13の表示とピン別の経路長",
        "W12_input": "制御電源の入力とF5",
        "W13_trip": "U2の遮断判定と起動",
        "PD1_bridge": "USB-CブリッジとPi端電圧",
        "PD1_thermal": "12 V電源と保護ICの温度",
    },
    "電源基板": {
        "precharge": "予備充電",
        "u11_veto": "U11の禁止判定",
        "assist_short": "予備充電系の短絡",
        "assist_gates": "補助経路のゲート",
        "input_limits": "入力電流の制限",
        "input_stress": "入力の電圧・電流ストレス",
        "sense_clamp": "検出端子のクランプ",
        "fuses": "ヒューズ",
        "pwr1_closure": "接点の投入時電流",
        "pwr1_coils": "リレーコイル電力",
        "pwr1_sense": "電圧の読取り",
    },
    "分配基板": {
        "pdb1_bias": "バイアス回路",
        "pdb1_cold": "初期放電の条件",
        "pdb1_gate": "ゲート電圧",
        "pdb1_thresholds": "放電のしきい値",
        "pdb1_traces": "配線の発熱と電圧降下",
        "pdb1_uvlo": "低電圧の判定",
    },
    "回生・放電": {
        "discharge_budget": "放電エネルギー",
        "rd_rms": "回生抵抗の実効電流",
        "rd_short": "回生抵抗の短絡時負担",
        "regen": "回生ケース一覧",
        "regen_events": "回生の時系列",
        "regen_sweep": "回生条件の感度",
        "residual": "残留電圧",
    },
    "熱": {
        "plate": "放熱板",
        "thermal_budget": "熱収支",
        "thermal_loop": "温度接点のループ",
        "ntc": "温度センサーの閾値",
    },
}
ASSEMBLIES = {
    "robot": "機体全体",
    "tokoguma_assembly": "機体全体",
    "robot_open": "開いた機体",
    "robot_crouch": "低い姿勢の機体",
    "body": "胴体全体",
    "body_open": "開いた胴体",
    "chassis": "主骨格と締結部",
    "chassis_exploded": "主骨格の分解配置",
    "skeleton": "主骨格",
    "layers": "電装の分解配置",
    "battery": "電池トレー一式",
    "cassette": "電池トレー一式",
    "leg_module": "左前脚",
    "leg_module_left": "左前脚",
    "lower": "下段",
    "pdb1": "分配基板",
    "pdb1_module": "分配基板",
    "pwr1": "電源基板",
    "pwr1_module": "電源基板",
    "radiator_module": "放熱板と抵抗",
    "spreader": "放熱板と抵抗",
    "frame_trial": "継ぎ目の仮組み",
    "HFS5-2020-236-TPW": "20角フレーム",
}
TABLES = {
    "placements": "3D形状・部品・工程の対応表",
    "parts": "製作部品表",
    "purchases": "機体の購入表",
    "frame_slots": "先入れナットの位置",
    "a1-mini": "造形時間と材料",
    "machining": "加工穴表",
    "wire_stock": "線材の参考長と既製線の長さ",
    "terminations": "端子の結線",
    "routes": "経路の座標",
    "assemblies": "組立モデルの検査用集計",
    "FL-print": "左前脚1本と試験片の造形見積",
    "frame-trial": "試験片の造形見積",
}
JIG = {
    "J02": "ロッドの芯間治具",
    "J03": "はめ合いの試験片",
    "J04": "大腿の断面試験片",
    "J05": "継ぎ目の試験片 A",
    "J06": "継ぎ目の試験片 B",
}


def classify(name, catalog):
    file = Path(name)
    folder = file.parts[0]
    stem = file.stem
    if folder == "analysis":
        [(section, label)] = [(section, d[stem]) for section, d in CALC.items() if stem in d]
        return "計算", section, label
    if folder in ("PWR1", "PDB1"):
        return "基板", folder, "実装照合図" if name.endswith(".html") else "各層のパターン図"
    if folder == "bom":
        return "部品表", "機体と配線", TABLES[stem]
    if folder == "tooling":
        if stem in JIG:
            return "治具・造形", "組立治具と試験片", JIG[stem]
        if stem in TABLES:
            return "治具・造形", "治具の一覧", TABLES[stem] + "（治具）"
        if stem == "tokoguma-FL-A1-mini":
            return "治具・造形", "印刷プロジェクト", "左前脚1本と試験片の6面"
        if stem == "tokoguma-J05-J06":
            return "治具・造形", "印刷プロジェクト", "継ぎ目の試験片2個"
        if stem == "frame_trial":
            return "治具・造形", "組立治具と試験片", ASSEMBLIES[stem]
    if stem == "tokoguma-a1-mini":
        return "治具・造形", "印刷プロジェクト", "A1 mini 全13面"
    if folder in ("stl", "dxf") or name.startswith("step/parts/"):
        return "単品CAD", file.suffix[1:].upper(), catalog[stem]["name"]
    if folder in ("step", "glb"):
        return "組立CAD", file.suffix[1:].upper(), ASSEMBLIES[stem]
    raise ValueError(name)


def library(root, hashes, catalog):
    """Every released CAD or calculation file must be reachable in the viewer."""
    for path, sha in sorted(hashes.items()):
        if not path.is_relative_to(CAD):
            continue
        group, section, title = classify(path.relative_to(CAD).as_posix(), catalog)
        record = {
            "path": path.as_posix(),
            "group": group,
            "section": section,
            "title": title,
            "sha": sha,
            "size": (root / path).stat().st_size,
            "ext": path.suffix[1:].upper(),
        }
        if path.suffix == ".csv":
            with (root / path).open(encoding="utf-8-sig", newline="") as f:
                table = reader(f, strict=True)
                columns = next(table)
                count = 0
                for row in table:
                    require(len(row) == len(columns), f"ragged CSV: {path}")
                    count += 1
                record.update(columns=columns, rows=count)
        yield record
