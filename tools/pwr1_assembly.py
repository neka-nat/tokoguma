"""Fabrication-side cross-reference for the two physical faces of PWR1.

The HTML shares the PDB1 viewer. Input pads come from the checked IPC-D-356
export. NCs are unique, duplicate tabs keep their physical locations and each
via is drawn only as a drilling. A front view is in the robot's +X orientation.
"""

from collections import defaultdict
import re

from tokoguma.onboard import pwr1
from tools import pdb1_assembly as viewer

LAYERS = (*viewer.LAYERS, "In1.Cu", "In2.Cu", "B.Paste", "B.Silkscreen")
SECTIONS = ("電池", "遮断", "予備充電", "脚出力", "補助電源", "監視", "パネル", "Pi", "取付", "K2導通確認")
CONNECT = {
    "J1": "W10　保護付きパックから。1 ＋、2 −。出力停止と隔離を確認。",
    "J2": "W11　放熱板中央の予備充電抵抗。2番はBUS。GNDには接続しません。",
    "J7": "W12　PDB1 J1へ。1 制御電源＋、2 GND。駆動停止時も電圧が残ります。",
    "J8": "W16　SM4を経てSTOPへ。1・2がK1、3・4がK2とK3。独立したNC接点を使用。",
    "J9": "W18　1～3はSM3へ。1 共通、2 RESET、3 START。4・5は放熱板の温度センサー。6・7はTS1～5の直列NCループ。",
    "J10": "W19　1・2・5・6をPiの物理16・14・17・18に接続。3と4は空き。",
    "J11": "U9のISP端子。電池、コイル給電と外部負荷を隔離。2番は電圧参照。3番は補助・確認用負荷、4番はK2の電流判定と共用。",
}
for n, leg in enumerate(("FL", "FR", "RR", "RL"), 1):
    CONNECT[f"J{n+2}"] = f"{leg}　XT{n}を経てPDB1 J{n}01へ。1 ＋、2 GND。F{n}開放後もC{n+10}の残電圧に注意。"


def section(ref):
    family, num = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
    n = int(num)
    if (ref in ("RS2", "Q12", "U14", "U15", "U16", "U17") or family == "R" and 85 <= n <= 113
            or family == "C" and 47 <= n <= 52):
        return 9
    if ref in "J1 D10 R81 R82 R83 R84 C46 U13 Q1 U1 RS1 D1 D2 D8 R76 U2 C1 C2 C3 C4".split():
        return 0
    if ref in "J2 K3 F7 Q4 Q6 Q7 Q10 Q11 R5 R6 R77 R78 R79 R80 U11 D7 D9 C42 C43 C45 RV3".split() or family == "R" and 53 <= n <= 68:
        return 2
    if family in ("K", "RV") or ref in "Q2 Q3 D3 R1 R2 R3 R4 R7 R8".split():
        return 1
    if (family == "J" and 3 <= n <= 6 or family == "F" and n <= 4
            or family in ("R", "C") and 11 <= n <= 14):
        return 3
    if ref in "J7 F5 F6 U3 U4 C5 C6 C7 C8 C9 D6 R52".split():
        return 4
    if ref in "J8 J9 R74 R75 Q9 C44 R44 R45 R46 C38 C39 C40".split():
        return 6
    if ref in "J10 Q8 U10 U12 R48 R49".split() or family == "R" and 69 <= n <= 73:
        return 7
    return 8 if family == "H" else 5


def from_ipc(path, parts):
    """Convert the A4 X / negative Y coordinates (0.0001 inch) to front-view mm."""
    holes = []
    pins = defaultdict(list)
    ox, oy = pwr1.ORIGIN
    for line in path.read_text().splitlines():
        if line[:3] not in ("317", "327", "367"):
            continue
        ref = line[20:26].strip()
        x, y = round(2 * ox - int(line[42:49]) * 0.00254, 4), round(2 * oy + int(line[50:57]) * 0.00254, 4)
        if line[:3] != "327":
            holes.append((x, y, round(int(line[33:37]) * 0.00254, 4)))
        if ref == "VIA":
            continue
        pin = int(line[27:31].strip() or "0")
        if not pin:
            continue
        part = pwr1.LAYOUT[ref]
        if line[:3] == "327" and line[38:41] != {"F": "A01", "B": "A04"}[part.side]:
            raise ValueError(f"SMD side: {ref} {pin}")
        net = part.pins()[pin]
        pins[ref].append([pin, x, y, f"unconnected-{ref}-{pin}" if net == "NC" else "/" + net])
    items = []
    for ref, row in parts.items():
        p = pwr1.LAYOUT[ref]
        note = CONNECT.get(ref, row["notes"])
        if ref.startswith("K"):
            note = "1→2、3→4が主接点。2・3は銅箔で接続。端子1～4は各2穴、5・6はコイルです。"
        pads = sorted(pins[ref])
        if row["type"] == "NPTH":
            pads = [[0, ox + p.x, oy - p.y, "unconnected-" + ref]]
            note = "絶縁支柱取付穴。M3、非めっき。"
        if not pads or ({pad[0] for pad in pads} != (set(p.pins()) or {0})):
            raise ValueError(f"assembly drawing: {ref}")
        margin = 3.2 if row["type"] == "WIRE" else 2.4 if row["type"] == "NPTH" else 0.85
        xx, yy = ([pt[i] for pt in pads] for i in (1, 2))
        x0, y0 = min(xx) - margin, min(yy) - margin
        box = dict(x=x0, y=y0, w=max(xx) + margin - x0, h=max(yy) + margin - y0)
        items.append({
            "ref": ref, "value": row["value"], "scope": SECTIONS[section(ref)], "side": p.side,
            "through": row["type"] != "SMD", "package": p.package, "manufacturer": row["manufacturer"],
            "mpn": row["mpn"] if row["mpn"] != "-" else "", "note": note,
            "wire": CONNECT.get(ref, ""), "warn": ref in ("J1", "J2", "J7", "J11"),
            "pins": pads, "box": {k: round(v, 4) for k, v in box.items()},
        })
    return {
        "outline": [(ox + x, oy - y) for x, y in pwr1.OUTLINE], "dual": True,
        "view": [ox - 91, oy - 60, 182, 120], "focus": "J1", "holes": holes,
        "parts": items, "sections": SECTIONS,
    }


def generate(src, board, cli, ipc, parts):
    data = from_ipc(ipc, parts)
    plots = src / "assembly"
    cli("pcb", "export", "svg", "-l", ",".join(LAYERS), "--mode-multi", "--page-size-mode", "1",
        "--exclude-drawing-sheet", "--drill-shape-opt", "0", "-o", plots, board)
    data["layers"] = {k: viewer.plot(plots / ("PWR1-" + k.replace(".", "_") + ".svg")) for k in LAYERS}
    viewer.write_view(ipc.with_name("PWR1-assembly.html"), "PWR1", "174 × 112", data, src)
