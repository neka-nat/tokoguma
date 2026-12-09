"""Writes docs/assembly.md (the illustrated assembly guide) from the step definitions."""

from __future__ import annotations

from pathlib import Path

from . import bom
from . import guide as G
from . import guide_steps as GS
from . import layout as lay
from .params import P

CIRCLED = {str(i): chr(0x2460 + i - 1) for i in range(1, 21)}
CIRCLED.update({c: chr(0x24B6 + ord(c) - ord("A")) for c in "ABCDEFGH"})


def _label(x) -> str:
    return CIRCLED.get(str(x), str(x))


def _step_md(st: G.Step, img: str) -> list:
    L = [f'<a id="{st.sid}"></a>', "", f"### {st.sid}. {st.title}", ""]
    if st.intro:
        L += [st.intro, ""]
    L += [f"![{st.sid} {st.title}]({img}/{st.sid}.png)", ""]
    if st.parts:
        L += ["| 図中 | 部品 | 数量 | 備考 |", "|:---:|---|:---:|---|"]
        for lab, name, qty, note in st.parts:
            L.append(f"| {_label(lab)} | {name} | {qty} | {note} |")
        L.append("")
    if st.text:
        L += ["**手順**", ""]
        L += [f"{i}. {t}" for i, t in enumerate(st.text, start=1)]
        L.append("")
    if st.checks:
        L += ["**確認**", ""]
        L += [f"- [ ] {c}" for c in st.checks]
        L.append("")
    return L


def insert_table() -> list:
    n_bh = len(lay.bulkhead_screws())
    n_j = len(lay.joint_screws())
    rows = [
        ("`yoke_in_L` / `yoke_in_R`", "M3", "2 / 個(計 8)", "P_in 板の外面、ブリッジ両端の 2 穴(46° と 134° の位置)"),
        ("`tub_front`", "M3", f"{n_bh + 4 + 4 + 6 + 4}", f"前端面 {n_bh}、電源ボード台座 4、デッキ支柱 4、上縁(蓋用)6、右壁(抵抗用)4"),
        ("`tub_rear`", "M3", f"{n_bh + n_j + 4 + 2}", f"後端面 {n_bh}、ジョイント壁 {n_j}、トレイ用 4、上縁(蓋用)2"),
        ("`bulkhead`", "M3", "4 / 個(計 8)", "上端面(蓋用)"),
        ("`shank_L` / `shank_R`", "M6", "1 / 個(計 4)", "先端(ゴム足用)"),
    ]
    L = ["| 部品 | サイズ | 数量 | 場所 |", "|---|:---:|:---:|---|"]
    L += [f"| {a} | {b_} | {c} | {d} |" for a, b_, c, d in rows]
    return L


def write_doc(path: Path, work: Path, samples: int = 28, force: bool = False) -> None:
    secs = GS.all_steps()
    steps = [s for sec in secs.values() for s in sec]
    img_dir = path.parent / "img" / "assembly"
    G.make_figures(steps, work, img_dir, samples=samples, force=force)
    img = "img/assembly"
    o1, o2 = secs["overview"]
    mb = bom.mass_budget()

    L: list = []
    A = L.append
    A("# tokoguma 組立手順書(図解)")
    A("")
    A("> 図・部品表は CAD モデルから自動生成している(`uv run tokoguma guide`)。内容を直すときは `src/tokoguma/guide_steps.py` を編集して再生成すること。")
    A("")
    A(f"![完成状態]({img}/O1.png)")
    A("")
    A(f"完成状態(約 {mb['total_g'] / 1000:.1f} kg)。脚の呼称は **FL**(左前)・**FR**(右前)・**RL**(左後)・**RR**(右後)。膝は 4 脚とも機体後方に曲がる。")
    A("")
    A("## 0. はじめに")
    A("")
    A("### 0.1 全体の流れ")
    A("")
    A("| 工程 | 内容 | 回数 |")
    A("|---|---|:---:|")
    for st in secs["leg"]:
        A(f"| [{st.sid}](#{st.sid}) | {st.title} | ×4 |")
    for st in secs["body"]:
        A(f"| [{st.sid}](#{st.sid}) | {st.title} | ×1 |")
    A("| [C](#C) | 立上げ前チェック | ×1 |")
    A("")
    A("脚モジュール(A)は胴体と独立に 4 組を先に完成させ、単体で動作確認してから胴体(B)に取り付ける。")
    A("**A3・A4・A5 で締めるねじは A6 で内部に隠れる**ため、工程の順番を入れ替えないこと。")
    A("")
    A("### 0.2 図の見方")
    A("")
    A("| 表示 | 意味 |")
    A("|---|---|")
    A("| グレーの部品 | すでに組み付けてある部品 |")
    A("| オレンジの部品 | この工程で取り付ける 3D プリント部品 |")
    A("| 実物の色の部品(黒いモータ、基板、バッテリなど) | この工程で取り付ける購入部品 |")
    A("| 赤い部品 | ねじ・ピン・ワッシャ・ナット |")
    A("| 青い矢印 | 部品を動かす方向 |")
    A("| 青い破線 | ねじ・ピンの軸線(どの穴に入るか) |")
    A("| ①②… / ⒶⒷ… | 図の下の表の番号(部品)/ 注目箇所。番号は工程ごとに振り直す |")
    A("")
    A("1 つの図に (a)(b) の 2 枚がある場合は (a) → (b) の順に作業する。")
    A("")
    A("### 0.3 脚モジュールの型と取付位置")
    A("")
    A("脚モジュールは左右対称の 2 種類(左型・右型)を 2 組ずつ作る。**図 A1–A9 はすべて左型(FL 用)** で、右型は鏡に映した形になる(手順は同じ)。")
    A("")
    A("| 取付位置 | モジュールの型 | yoke_in | shank |")
    A("|---|---|---|---|")
    A("| FL(左前) | 左型 | `yoke_in_L` | `shank_L` |")
    A("| FR(右前) | 右型 | `yoke_in_R` | `shank_R` |")
    A("| RL(左後) | 右型 | `yoke_in_R` | `shank_L` |")
    A("| RR(右後) | 左型 | `yoke_in_L` | `shank_R` |")
    A("")
    A("後脚はモジュールを前後逆向き(HAA モータが胴体側 = 機体前側)に取り付ける。膝を 4 脚とも機体後方へ曲げるため、後脚では shank の L/R が前脚と入れ替わり、**膝は HAA モータと反対の側へ曲がる**(前脚は HAA モータの側へ曲がる)。yoke_out・thigh・crank は 4 脚共通。")
    A("")
    A("### 0.4 工具・消耗品")
    A("")
    A("| 工具 | 用途 |")
    A("|---|---|")
    A("| 六角レンチ 2 mm | M3 ボタンボルト |")
    A("| 六角レンチ 2.5 mm | M3 キャップボルト(ブリッジ) |")
    A("| **L 形**六角レンチ 3 mm(短辺 約 20 mm) | M4 キャップボルト。B5・B6 では L 形の短辺が必須 |")
    A("| スパナ 10 mm ×2 | M6 ボルト・ナット(ロッド) |")
    A("| スパナ 13 mm ×2 | M8 ボルト・U ナット(膝) |")
    A("| スパナまたはボックス 5.5 mm | M3 U ナット |")
    A("| はんだごて + インサート用こて先 | 熱圧入インサート |")
    A("| Ø4 リーマ(または Ø4.0 ドリル)、Ø4.1 ドリル | ピン穴・出力フランジ用ねじ穴の仕上げ |")
    A("| 万力と当て板 | 軸受の圧入 |")
    A("| ノギス | ロッド長 180.0 mm の調整 |")
    A("| ねじロック剤(中強度)、結束バンド | |")
    A("| はんだ付け・圧着工具一式 | ハーネス製作 |")
    A("")
    A("### 0.5 締付トルクの目安")
    A("")
    A("| ねじ | 相手 | トルク |")
    A("|---|---|:---:|")
    A("| M3×10 ボタン | モータ取付フランジ(アルミ) | 1.0 N·m |")
    A("| M4 キャップ | モータ出力フランジ(ねじ深さ 6 mm) | 2.0 N·m + ねじロック剤 |")
    A("| M3 キャップ(ブリッジ) | U ナット / インサート | 0.8 N·m |")
    A("| M3 ボタン | 樹脂のインサート | 0.6 N·m |")
    A("| M6×20 | 薄ナット(ロッドのピン) | 4 N·m + ねじロック剤 |")
    A("| M8 U ナット | 膝軸 | ガタが消えて軽く回る位置まで |")
    A("")
    A("樹脂部品を座屈させないこと。出力フランジの M4 はねじ込み深さが浅い(約 5 mm)ので、指定の長さ以外のねじを使わない(長いと底付きし、短いとねじ山を傷める)。")
    A("")
    A("### 0.6 3D プリント部品")
    A("")
    A(f"![造形部品一覧]({img}/O2.png)")
    A("")
    A("| 図中 | 部品(STL 名) | 数量 | 材料・質量 |")
    A("|:---:|---|:---:|---|")
    for lab, name, qty, note in o2.parts:
        A(f"| {_label(lab)} | {name} | {qty} | {note} |")
    A("")
    A("STL は `out/stl/`(造形姿勢のまま出力済み)。造形条件は [design.md §4](design.md)、購入部品とねじの一覧は [bom.md](bom.md) を参照。")
    A("")
    A("### 0.7 事前準備")
    A("")
    A("**(1) 熱圧入インサート** — 下表の穴に圧入する(計 M3 × 61、M6 × 4)。面一か、わずかに沈む程度まで入れる。")
    A("")
    L += insert_table()
    A("")
    A("**(2) 穴の仕上げ**")
    A("")
    A("- thigh / crank / seat_spacer / bulkhead の出力フランジ用の穴: ねじ穴 6 個を Ø4.1、ピン穴 3 個を Ø4.0(リーマ)で通す。ピンが手で押して入る程度にする。")
    A("- thigh の膝の軸受座(Ø22.05): 608ZZ が軽い圧入になることを試し刷りで確認する。")
    A("")
    A("**(3) モータの設定** — 組み付け前に RobStride の PC ツール(または CAN)で各モータの CAN ID を設定し、ラベルを貼る: **HAA = 1、HFE = 2、KFE = 3**(脚ごとに CAN バスが分かれているので、4 脚とも同じ番号でよい)。")
    A("")
    A("**(4) ハーネスの製作** — 種類・切断長・コネクタは [bom.md §4](bom.md)、配線の考え方は [harness.md](harness.md) を参照。脚 1 本あたり W1(トランク)・W2・W3・終端プラグの 4 点。")
    A("")
    A("## A. 脚モジュールの組立(4 組)")
    A("")
    A("図は左型(FL 用)。右型は左右が逆になる。1 組あたりモータ 3 台、質量 約 1.9 kg。")
    A("")
    for st in secs["leg"]:
        L += _step_md(st, img)
    A("## B. 胴体の組立と総組立")
    A("")
    A("図の向き: 特記なき限り機体の**左前上方**から見ている(バッテリの開口がある面が機体左側)。")
    A("")
    for st in secs["body"]:
        L += _step_md(st, img)
    A('<a id="C"></a>')
    A("")
    A("## C. 立上げ前チェック")
    A("")
    A("1. **バッテリを挿す前に**、テスタで XT60 の + と − の間、および各 XT30 分岐の + と − の間が短絡していないことを確認する。")
    A("2. CAN ハブの終端 DIP スイッチが ON、各脚の KFE モータ下ポートに終端プラグが付いていることを確認する。")
    A("3. 機体を台に載せて脚を浮かせ、バッテリを左側面から挿入する。電源ボードの起動音を確認する。")
    A("4. Raspberry Pi から `can0`〜`can4` を 1 Mbps で起動し、各バスでモータ 3 台(ID 1, 2, 3)の応答と、電源ボードの電圧値を確認する。")
    A("5. 関節のゼロ点を設定する(基準姿勢に合わせて各モータにゼロ設定コマンドを送る)。")
    A("6. ソフトウェアに関節リミット(HAA ±35°、大腿 ±70°、膝内角 40〜140°)と低電圧停止(33 V)を設定する。禁止姿勢は [design.md §6](design.md) を参照。")
    A("7. 低ゲイン・低電流制限で 1 関節ずつ動かし、回転方向と干渉を確認してから立位へ移行する。")
    A("")
    A("## D. 分解・再整備のメモ")
    A("")
    A("組立後に手が届かなくなるねじがある。増し締めや交換のときは次の順で分解する。")
    A("")
    A("| 触りたい箇所 | 先に外すもの |")
    A("|---|---|")
    A("| thigh の M4 ×6(A3)、crank の M4 ×6・クランク側ロッドピン(A4, A5) | ロッドのレバー側ピン(A8)→ ブリッジのボルト 6 本(A6)を外し、外側ユニットを抜く |")
    A("| HAA モータ取付の M3 ×9(A1)、bulkhead の M3×12(B4) | 脚モジュールを胴体から外す(B5 / B6) |")
    A("| 前脚の取付 M4 ×6(B5) | 蓋と電装デッキ(B7)を外す |")
    A("| 後脚の取付 M4 ×6(B6) | バッテリを抜く(開口から作業) |")
    A("| 電源ボード | 蓋と電装デッキを外す |")
    A("| ケーブルトレイ、ヒューズ | ヒューズはバッテリを抜いた開口から届く。トレイを抜くには前後のタブを分離する(B2) |")
    A("")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", path, "and", len(steps), "figures in", img_dir)
