# tokoguma

tokoguma は、RobStride RS02 を各脚に3台、合計12台使う四脚ロボットです。家庭用3Dプリンターで造形できる機構部品と、長さ指定で購入できるミスミのアルミフレームを組み合わせます。機体のCAD、専用基板2枚のKiCadデータ、部品表、組立図を公開しています。

**[製作ナビで機体を3D表示](https://neka-nat.github.io/tokoguma/)** ・ [左前脚を作る](https://neka-nat.github.io/tokoguma/fl.html) ・ [CADと基板資料を探す](https://neka-nat.github.io/tokoguma/guide.html#models)

[![tokoguma の全体図。4本の脚と胴体下の電池トレー](docs/main/img/robot_iso3.png)](https://neka-nat.github.io/tokoguma/)

**PWR1 Rev 0.5 と PDB1 Rev 0.6 に組み合わせる候補は10S1P・4.5 Ahの保護付き電池パックです。** [DNKのP45Bパック](https://www.dnkpower.com/molicel-p45b-inr21700-p45b/) のうち、`DNK-LTB10S1PC21P45B` の **連続20 A・110 × 30 × 143 mm** 仕様を想定しています。同一型番に別仕様があります。[選定理由と適合条件](docs/main/battery.md)

**製作範囲は無通電の仮組みです。** メーカーによる保護仕様の確認と実機評価が済むまで、機体を支持台で支え、取付確認にはダミーを使ってください。実電池の接続は保留です。停止性能、耐荷重、発熱、歩行は未検証です。歩行制御ソフトは含みません。[安全上の注意と確認項目](docs/main/safety.md)

PWR1 Rev 0.5は主リレーK2の導通を[起動時の電流試験](docs/main/simulation.md#sim-charge)で確認し、[2接点の中点電圧](docs/main/simulation.md#sim-midpoint)も監視します。計算では試験後に両方の接点が開くとRUNを解除できました。片側だけの開放やPiの判定直前の開放には見逃しが残ります。

[回路シミュレーション](docs/main/simulation.md)では、[脚の断線時](docs/main/simulation.md#sim-local)にモーター端が60 Vに達し、[繰り返し回生](docs/main/simulation.md#sim-ripple)で電解コンデンサの定格電流を超える例があります。

**PDB1 Rev 0.6のJ2は12 Vです。旧版のW13やPiの40極に接続しないでください。** [PD1を介してUSB-CでPi 5に給電](docs/main/power.md#w13-supply)します。5 V・5 A連続は設計目標で、負荷試験と保護の確認が必要です。[工場実装の手配](docs/main/parts.md#jlcpcb)は全110点を基本とします。

## 最初に試す

[製作ナビ](https://neka-nat.github.io/tokoguma/)をブラウザーで開きます。インストールは不要です。例えば[緑のSTART](https://neka-nat.github.io/tokoguma/index.html#view=cover&part=cover/start)と[黒のRESET](https://neka-nat.github.io/tokoguma/index.html#view=cover&part=cover/reset)を選ぶと、共通のスイッチ本体、色別のキャップ、回り止めと配線を確認できます。

- **部品を探す**　機体をドラッグして回転し、部品を選ぶと、その位置での使用数、1台分の数量、購入候補や加工データを確認できます。検索欄には型番や `PWR1 D2` などの部品番号も入力できます。
- **[配線を調べる](https://neka-nat.github.io/tokoguma/index.html#panel=wiring)**　「配線」で1本あたりの参考長、線径、両端のコネクタ、既製品の購入候補を検索できます。詳細から3D経路と結線を確認し、配線CSVを保存できます。長さは実測前です。[W13](docs/main/parts.md#w13)はPDB1からPD1へ12 Vを送る20 AWGの2本です。
- **組み方を見る**　「組立手順」で図と確認事項を開き、「手順の原文」で製作ガイドに移動します。鎖のアイコンで選択中の部品や工程へのリンクをコピーできます。「資料一覧」には組立・単品CAD、基板資料、計算表を収録しています。
- **脚から試す**　「左前脚を作る」では1本分の部材と試験片、6面の3MF、組立手順、測定記録、印刷用の作業票を使えます。記録を別の場所に移す前に「記録を保存（JSON）」で書き出してください。

オフラインで使う場合は、[配布物の生成手順](docs/development.md#distribution)で作成したCAD同梱ZIP（`tokoguma.zip`）をすべて展開し、`tokoguma/index.html` を開きます。販売店やメーカーのサイトを見るときはインターネット接続が必要です。

GitHubのソース一式に含まれる図や試験片は次の手順でも確認できます。

1. リポジトリを **Code → Download ZIP** で取得し、展開したフォルダーの [`docs/main/shell.html`](docs/main/shell.html#figure) をブラウザーで開きます。胴体を回転・分解し、造形範囲を選んで所要時間を確認できます。HTMLは同じフォルダーの画像とJavaScriptを使います。
2. [必要な部品を確認](docs/main/parts.md)し、[継ぎ目の試験片 J05＋J06](docs/main/tokoguma-J05-J06.3mf) を Bambu Studio で開きます。A1 mini の1面で約24 g、約1時間25分の見積もりです。
3. [上下2本のフレームに試験片を通し](docs/main/frame.md)、ガイド、段の重なり、穴の位置を確認します。脚から試す場合は [13面の3MF](docs/main/tokoguma-a1-mini.3mf) の01・02と[左前脚の組立図](docs/main/leg-assembly.pdf)を使います。

## 製作ガイド

| 目的 | 手順とデータ |
|---|---|
| 部材をそろえる | [調達方法](docs/main/parts.md) ・ [購入品](docs/main/purchases.csv) ・ [製作部品](docs/main/parts.csv) ・ [金属加工の寸法](docs/main/machining.csv) |
| 基板の実装を依頼する | [実装前の部品確認](docs/main/parts.md#pcb-sourcing) ・ [JLCPCBでの指定](docs/main/parts.md#jlcpcb) ・ [入稿ファイルの作り方](docs/development.md#jlcpcb-export) |
| 3Dプリントする | [プレート番号・数量・造形方向](docs/main/printing.md) ・ [A1 mini用3MF](docs/main/tokoguma-a1-mini.3mf) ・ [スライス見積表](docs/main/a1-mini.csv) |
| 胴体と脚を組む | [胴体の組み方](docs/main/frame.md) ・ [機体全体の組立手順](docs/main/assembly.md) ・ [脚の組立図 7枚](docs/main/leg-assembly.pdf) ・ [原寸照合図 14枚](docs/main/fit.pdf) |
| 電装を確認する | [電源と回生](docs/main/power.md) ・ [電装図 9枚](docs/main/wiring.pdf) ・ [端子表](docs/main/terminations.csv) ・ [線材表](docs/main/wire_stock.csv) ・ [電池の適合条件](docs/main/battery.md) |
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
| 造形品 | 脚16個と胴体4個。PETGで約1.93 kg、約87時間08分。試験片を除くスライサーの見積もり |
| 制御 | Raspberry Pi 5、USB-CAN Hub、BNO085 |
| 電源 | 公称36 V、充電上限42.0 V、機体の入力予算は合計12 A。PWR1で電池端子の電圧と駆動許可を監視し、PDB1で脚ごとに回生を吸収。充電は機外のみ |
| 機体質量 | 保護・保持材込みの電池を900 gと仮定した推定約12.52 kg |

## CADを生成する

[uv](https://docs.astral.sh/uv/) を導入し、リポジトリのルートで実行します。組立図や3MFを見るだけならこの作業は不要です。

```sh
uv run --locked tokoguma build
uv run --locked tokoguma audit
```

全体のSTEPは `out/main/step/tokoguma_assembly.step`、胴体は `out/main/step/body.step`、個別の造形用STLは `out/main/stl/` に出力されます。[設計変更・検査・配布用ZIPの作り方](docs/development.md)

3D上の部品から製作資料を引くには、`out/main/bom/placements.json` の配置IDを使います。CAD同梱ZIPの `catalog.json` には、配置ごとの使用数、購入候補、組立図、検査票との対応も収録しています。

## ライセンス

| 対象 | ライセンス |
|---|---|
| 機構・回路設計、CAD、製作用データ | [CERN-OHL-P-2.0](LICENSES/CERN-OHL-P-2.0.txt) |
| コード、ファームウェア、ツール | [MIT](LICENSES/MIT.txt) |
| 文書・説明図 | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |

対象が混在するファイルの扱いと第三者の権利については [LICENSE](LICENSE) を参照してください。文書のクレジット例は「[tokoguma](https://github.com/neka-nat/tokoguma) / neka-nat and tokoguma contributors / [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)」です。変更した場合はその旨も明記してください。
