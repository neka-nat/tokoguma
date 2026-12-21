# tokoguma

tokoguma は、RobStride RS02 を各脚に3台、合計12台使う四脚ロボットです。家庭用3Dプリンターで造形できる機構部品と、長さ指定で購入できるミスミのアルミフレームを組み合わせます。機体のCAD、専用基板2枚のKiCadデータ、部品表、組立図を公開しています。

[![tokoguma の全体図。4本の脚と胴体下の電池トレー](docs/main/img/robot_iso3.png)](docs/main/shell.html)

**PWR1 Rev 0.5 と PDB1 Rev 0.4 に組み合わせる候補は10S1P・4.5 Ahの保護付き電池パックです。** [DNKのP45Bパック](https://www.dnkpower.com/molicel-p45b-inr21700-p45b/) のうち、`DNK-LTB10S1PC21P45B` の **連続20 A・110 × 30 × 143 mm** 仕様を選びました。同一型番に別仕様があります。[選定理由と適合条件](docs/main/rfq.md) ・ [照会票と原寸図（日本語）](docs/main/battery-rfq.pdf) ・ [RFQ and drawing (English)](docs/main/battery-rfq-en.pdf)

**製作範囲は無通電の仮組みです。** メーカーによる保護仕様の確認と実機評価が済むまで、機体を支持台で支え、取付確認にはダミーを使ってください。実電池の接続は保留です。停止性能、耐荷重、発熱、歩行は未検証です。歩行制御ソフトは含みません。[安全上の注意と確認項目](docs/main/safety.md)

PWR1 Rev 0.5は主リレーK2の導通を[起動時の電流試験](docs/main/simulation.md#sim-charge)で確認し、[2接点の中点電圧](docs/main/simulation.md#sim-midpoint)も監視します。計算では試験後に両方の接点が開くとRUNを解除できました。片側だけの開放やPiの判定直前の開放には見逃しが残ります。

[回路シミュレーション](docs/main/simulation.md)では、脚の断線時にモーター端が60 Vに達し、[繰り返し回生](docs/main/simulation.md#sim-ripple)で電解コンデンサの定格電流を超える例があります。[脚の放電回路を各軸に分ける案](docs/main/simulation.md#sim-pad)と[各軸に2系統を置く案](docs/main/simulation.md#sim-twin)は比較段階です。現行基板には追加していません。

## 最初に試す

CAD入りの配布ZIPを使う場合は、展開後に `tokoguma/index.html` を開くと、組立ガイドとCAD一覧をまとめて参照できます。ソース一式から始める場合は次の手順を使ってください。

1. リポジトリを **Code → Download ZIP** で取得し、展開したフォルダーの [`docs/main/shell.html`](docs/main/shell.html#figure) をブラウザーで開きます。胴体を回転・分解し、造形範囲を選んで所要時間を確認できます。HTMLは同じフォルダーの画像とJavaScriptを使います。
2. [必要な部品を確認](docs/main/parts.md)し、[継ぎ目の試験片 J05＋J06](docs/main/tokoguma-J05-J06.3mf) を Bambu Studio で開きます。A1 mini の1面で約24 g、約1時間25分の見積もりです。
3. [上下2本のフレームに試験片を通し](docs/main/frame.md)、ガイド、段の重なり、穴の位置を確認します。脚から試す場合は [13面の3MF](docs/main/tokoguma-a1-mini.3mf) の01・02と[左前脚の組立図](docs/main/leg-assembly.pdf)を使います。

## 製作ガイド

| 目的 | 手順とデータ |
|---|---|
| 部材をそろえる | [調達方法](docs/main/parts.md) ・ [購入品](docs/main/purchases.csv) ・ [製作部品](docs/main/parts.csv) ・ [金属加工の寸法](docs/main/machining.csv) |
| 基板の実装を依頼する | [部品調達と保留品](docs/main/parts.md#pcb-sourcing) ・ [JLCPCBでの指定](docs/main/parts.md#jlcpcb) ・ [入稿ファイルの作り方](docs/development.md#jlcpcb-export) |
| 3Dプリントする | [プレート番号・数量・造形方向](docs/main/printing.md) ・ [A1 mini用3MF](docs/main/tokoguma-a1-mini.3mf) ・ [スライス見積表](docs/main/a1-mini.csv) |
| 胴体と脚を組む | [胴体の組み方](docs/main/frame.md) ・ [機体全体の組立手順](docs/main/assembly.md) ・ [脚の組立図 7枚](docs/main/leg-assembly.pdf) ・ [原寸照合図 14枚](docs/main/fit.pdf) |
| 電装を確認する | [電源と回生](docs/main/power.md) ・ [電装図 8枚](docs/main/wiring.pdf) ・ [端子表](docs/main/terminations.csv) ・ [線材表](docs/main/wire_stock.csv) ・ [電池の仕様照会](docs/main/rfq.md) |
| 通電前に回路を検討する | [回路シミュレーション](docs/main/simulation.md) ・ [回生、予備充電、電池の投入と遮断の条件](tools/spice/cases.py) |
| 現物を測る | [検査票](docs/main/inspection.pdf) ・ [記入用CSV](docs/main/inspection.csv) |
| 設計を変更する | [プロジェクト構成と再生成手順](docs/development.md) ・ [機体パラメーター](src/tokoguma/params.py) ・ [PWR1](electronics/PWR1/README.md) ・ [PDB1](electronics/PDB1/README.md) |

## 胴体の構造

[![共通のボディを前後に配置した胴体の分解図](docs/main/img/chassis_exploded_frame.png)](docs/main/frame.md)

アルミフレームは `HFS5-2020-236-TPW` を4本使います。股関節の取付面、側面、床を一体で造形し、同じボディを前後に1個ずつ配置します。制御デッキと電池トレーを合わせて、**胴体の造形部品は3種類、4個**です。放熱板と耐熱ガード類には別途、金属と耐熱絶縁板を使います。

| 項目 | 設計値 |
|---|---|
| 駆動・機構 | 12自由度、各脚の大腿と下腿のリンク長は各180 mm |
| 基準姿勢 | 前後の股軸間437 mm、左右の足先中心間211 mm、足先球中心から股軸まで310 mm |
| 造形品 | 脚16個と胴体4個。PETGで約1.94 kg、約87時間20分。試験片を除くスライサーの見積もり |
| 制御 | Raspberry Pi 5、USB-CAN Hub、BNO085 |
| 電源 | 公称36 V、充電上限42.0 V、機体の入力予算は合計12 A。PWR1で電池端子の電圧と駆動許可を監視し、PDB1で脚ごとに回生を吸収。充電は機外のみ |
| 機体質量 | 保護・保持材込みの電池を900 gと仮定した推定約12.47 kg |

## CADを生成する

[uv](https://docs.astral.sh/uv/) を導入し、リポジトリのルートで実行します。組立図や3MFを見るだけならこの作業は不要です。

```sh
uv run --locked tokoguma build
uv run --locked tokoguma audit
```

全体のSTEPは `out/main/step/tokoguma_assembly.step`、胴体は `out/main/step/body.step`、個別の造形用STLは `out/main/stl/` に出力されます。[設計変更・検査・配布用ZIPの作り方](docs/development.md)

## ライセンス

| 対象 | ライセンス |
|---|---|
| 機構・回路設計、CAD、製作用データ | [CERN-OHL-P-2.0](LICENSES/CERN-OHL-P-2.0.txt) |
| コード、ファームウェア、ツール | [MIT](LICENSES/MIT.txt) |
| 文書・説明図 | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |

対象が混在するファイルの扱いと第三者の権利については [LICENSE](LICENSE) を参照してください。文書のクレジット例は「[tokoguma](https://github.com/neka-nat/tokoguma) / neka-nat and tokoguma contributors / [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)」です。変更した場合はその旨も明記してください。
