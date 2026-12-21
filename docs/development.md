# 設計データの構成と再生成

[機体](../README.md) ・ [製作ガイド](main/assembly.md) ・ [部品調達](main/parts.md) ・ [ライセンス](../LICENSE)

機体のCADは [build123d](https://github.com/gumyr/build123d) を使うPythonコードから生成します。回路と基板はKiCadプロジェクトを編集します。組立図と3MFはそのまま利用できます。

## ファイルの場所

| 場所 | 内容 |
|---|---|
| `docs/main/` | [構造とプレートの表示](main/shell.html)、組立・調達手順、3MF、図面、CSV |
| `src/tokoguma/` | [寸法と座標系](../src/tokoguma/params.py)、[共通ボディ](../src/tokoguma/parts_body.py)、[制御デッキ](../src/tokoguma/body.py)、[脚](../src/tokoguma/parts_leg.py)、[治具](../src/tokoguma/fixture.py) |
| `src/tokoguma/onboard/` | [全体組立](../src/tokoguma/onboard/assembly.py)、[フレーム](../src/tokoguma/onboard/profiles.py)、[電池候補とJ1監視](../src/tokoguma/onboard/battery.py)、[電池トレー](../src/tokoguma/onboard/cassette.py)、[部品表](../src/tokoguma/onboard/bill.py)、[ハーネス](../src/tokoguma/onboard/wiring.py) |
| `electronics/PWR1/` | [主電源・監視基板](../electronics/PWR1/README.md)、専用ライブラリ、BOM、`firmware/` の停止監視コードとホスト側サンプル |
| `electronics/PDB1/` | [分配・放電基板](../electronics/PDB1/README.md)、専用ライブラリ、BOM |
| `tools/` ・ `tests/` | 資料・基板データの出力ツールと自動テスト |
| `out/main/` | ローカルで再生成できるCAD、部品表、計算と検査の出力。Git管理外 |

## CADの生成と検査

Python 3.14 と [uv](https://docs.astral.sh/uv/) を使います。以下はリポジトリを展開したディレクトリで実行してください。`uv.lock` を使って依存ライブラリを解決します。通常のCAD出力にBlenderやKiCadは不要です。

```sh
uv run --locked tokoguma info
uv run --locked tokoguma build
uv run --locked tokoguma audit
uv run --locked tokoguma check
uv run --locked python -m unittest discover -s tests -v
```

- `info` は寸法、質量、静的な荷重と回生の試算を表示します。
- `build` は機体と治具を出力します。`audit` はそのファイルを読み戻して部品表と照合します。機体と放熱板の質量から電装の計算表も再計算し、各CSVを照合します。照合後に計算表が変わると配布用ZIPの生成を中止します。未使用の旧ファイルが混ざると照合に失敗するので、設計を切り替える場合は出力先を分けてください。例として `uv run --locked tokoguma build out/fit` を実行した場合、`audit out/fit` と `check out/fit` を使います。
- `check` は現行ソースから選んだ姿勢の干渉と、取り外し経路などの距離を検査します。完了まで数十分かかる場合があります。成功時の `SAMPLES_ONLY` は指定したケースだけが対象です。[実機で必要な確認](main/safety.md)も参照してください。
- ホスト上のファームウェア試験にはCコンパイラとMakeを使います。単独では `make -C electronics/PWR1/firmware test` を実行します。機体への書き込みは行いません。

| `out/main/` からの相対パス | 用途 |
|---|---|
| `step/tokoguma_assembly.step` ・ `glb/robot.glb` | 配線を含む機体全体 |
| `step/body.step` ・ `glb/body.glb` | 電池と電装を含む胴体。配線の経路は全体モデルを使用 |
| `step/chassis.step` ・ `glb/chassis_exploded.glb` | 機構部分と分解図 |
| `step/skeleton.step` ・ `step/purchased/` | 角材4本と先入れナット、購入材の照合形状 |
| `step/parts/` ・ `dxf/` ・ `stl/` | 単品、平板の輪郭、造形方向に合わせたメッシュ。単位はmm |
| `tooling/` | ロッド長治具J02と造形試験片J03～J06 |
| `bom/` | 数量、加工穴、溝、配線経路、端末。加工前に図面と公差を別途確認 |
| `analysis/` ・ `check/` ・ `templates/` | 計算値、干渉結果、計測用の空欄CSV。実測値は含まない |

## 回路の過渡解析

[回路シミュレーション](main/simulation.md)はCADの生成とは独立に実行できます。ngspiceとC11対応の `cc` を用意し、`uv run --locked python -m tools.spice` を実行すると、`out/spice/quick.html` に代表波形、`out/spice/index.html` に全波形、`out/spice.zip` に計算条件と結果がまとまります。K2の電流試験と中点監視、Piの読取周期・位相とU9の時計の感度、比較用の分散放電回路、脚内の3軸の電源配線を含みます。検査対象と仮定は[計算条件](main/simulation.md#sim-run)を参照してください。再計算時は `--out out/spice-2` のように未使用の出力先を指定します。

[繰り返し回生と電解コンデンサの負担](main/simulation.md#sim-ripple)は計算時間とメモリが増えるため分けています。`uv run --locked python -m tools.spice.burst --jobs 3` で `out/braking/` に条件別・部品別・パルス別の結果、`out/braking.zip` に入力回路と結果を保存します。各条件を2通りの刻みで比較します。数値の差が許容範囲を超えた場合は刻みを半分にし、再計算の理由を `run.json` に記録します。定格超過の判定が刻みによって変わると停止します。

両方の計算後に `uv run --locked python -m tools.review_power` で `out/power-review.html` を作ります。HAA端の容量の有無だけが違う192組を比較し、電圧、脚内と分岐のピーク電流、採用した時間刻みを表示します。[2系統案](main/simulation.md#sim-twin)では片側の喪失を含む192条件の配線電流と、[予備充電への影響](main/simulation.md#sim-twin-start)を確認できます。[電池端の放電計算](main/simulation.md#sim-decay)では遮断20条件のしきい値到達を照合し、部品のばらつきによる範囲も表示します。すでにある結果を使う場合は `--spice` と `--braking` で入力先、`--out` で新しいHTMLファイル名を指定できます。入力のハッシュ、計算条件、時間刻みの履歴を照合するため、変更前の結果と変更後の結果を混ぜると停止します。

起動時のK2導通試験の[直流しきい値と電流の余裕](main/simulation.md#sim-window)は、`uv run --locked python -m tokoguma.onboard.contact` で確認できます。過渡解析に使う相関した誤差とは別に、各抵抗・電源・出力などの上下限を独立に組み合わせます。

`uv run --locked python -m unittest -v tests.test_spice tests.test_power_review` で配線と定数、波形の欠落、判定、比較画面と配布物の回帰試験を実施します。Node.jsがある場合は、波形と比較画面のJavaScriptの構文も確認します。環境変数 `TOKOGUMA_CHROMIUM` にChromeかChromiumの実行ファイルの絶対パスを設定すると、代表波形の通常起動例をヘッドレスで開き、表示内容も照合します。外部ツールのない環境では該当試験がスキップされます。結果を公開する前にスキップの有無を確認してください。

さらに、avr-gcc・avr-libc・libsimavrの開発用ヘッダとライブラリがある環境では、次のコマンドで[実機向けバイナリの照合](main/simulation.md#sim-avr)ができます。出力先を変えた場合は `SPICE` に絶対パスを指定します。通常のテストと分けて実行します。

```sh
make -C electronics/PWR1/firmware simulate SPICE="$PWD/out/spice"
make -C electronics/PWR1/firmware simulate-all SPICE="$PWD/out/spice" REPLAY_JOBS=4
```

<a id="pulse-study"></a>

### 短い回生とK2開放・接点抵抗を追加で比較する

1行目は[5 msの回生](main/simulation.md#sim-pulse)と[HAAの直列抵抗・引出し線](main/simulation.md#sim-leads)など444条件、2行目は[接点抵抗による損失](main/simulation.md#sim-contact-load)と[試験負荷を切った後の電流変化](main/simulation.md#sim-turnoff)の計121条件です。3行目は通常の単発・繰り返し計算と追加の2つの計算が終わってから実行します。どちらか一方だけを取り込む場合は、使う方のオプションだけを指定します。

```sh
uv run --locked python -m tools.pulse_compare --jobs 3
uv run --locked python -m tools.contact_load --jobs 3
uv run --locked python -m tools.review_power --pulses out/pulses --contacts out/contacts --out out/power-review-all.html
```

各ディレクトリの `run.json` に入力ファイルのSHA-256と条件数、`steps.csv` に時間刻みを半分にしたときの数値差を記録します。追加の繰り返し試験は `braking_steps.csv` を参照します。各条件で使った回路は `decks/` にあり、`make` の `simulate-all` には上の各ディレクトリも `SPICE` で指定できます。再計算には既存のディレクトリとZIPに重ならない `--out` を使ってください。

<a id="measurements"></a>

## 電源と熱の計測記録

`analysis/pack_load_line.csv` は電池の開放電圧からJ1までの電圧降下、`pack_window.csv` はU13の上昇・下降しきい値、`pack_hold_up.csv` は孤立したJ1側の放電時間を示します。条件は[電池の仕様照会](main/rfq.md)と[PWR1の監視回路](../electronics/PWR1/README.md#pack-window)を参照してください。いずれも計算例です。

`build` が `out/main/templates/` に列名だけのCSVを作ります。記録は別のディレクトリにコピーして使い、計測器の帯域、同期間隔、精度、プローブの位置、基板の版と試験条件を[検査票](main/inspection.csv)に記入します。既存ファイルは上書きされません。列を更新したときは別の出力先で空欄CSVを再生成します。

- `power.csv` は時刻をµsで記録します。`bat_v` はJ1のPACK、`block_v` はQ1のドレイン、`ks_v` はR76を介したU1のCATHODE端子、`mid_v` はK1とK2の間、`pre_v` はK3の下流です。`bus_v`、`branch_v`、`kfe_v` は共通バス、分岐、脚の遠端です。Q1の両端は `block_v - bat_v`、U1の検出差は `ks_v - bat_v` で求めます。区間ごとに戻り線を識別します。
- PACKの測定上限（誤差込み）が42.0 Vを超える場合と、駆動中の測定下限が30.02 Vを下回る場合は要確認です。測定上限が駆動下限を割るか、測定下限がU13の過電圧判定の試算上限（約44.74 V）を超えた区間では、停止と再投入の操作順も点検します。この範囲内でもU13は作動し得ます。実際の判定、CLEAR_N、U7の出力は同期波形で確認します。
- `bat_a` と `branch_a` は電源から負荷を正とし、枝電流はヒューズを通る導体で記録します。`assist_a` はF7を通る電流、W11とRDの電圧・電流は抵抗で消費するときに積が正となる向きです。積算値は測定区間ごとに扱い、同じエネルギーを重複して足しません。
- 末尾5列は0か1です。`ts_open` はTS直列回路の開放、`stop` は停止要求、`drive` は実測した駆動給電状態、`reset`、`start` は各操作を表します。給電の解除から機械的な停止までは別に測ります。
- `thermal.csv` は時刻を秒、各温度を°Cで記録します。抵抗5個、温度スイッチ5個、板と基板、リレー、変換器、端子、電解コンデンサ、周囲を区別します。`leg.csv` は荷重、変位、関節の温度などを扱います。

`uv run --locked tokoguma inspect power --help` で指定方法を確認します。実際の電圧誤差上限を `--voltage-error-v`、許容サンプル間隔を `--max-gap-us`、事前に定めた遮断時間の評価には `--stop-limit-us` を指定します。温度は `uv run --locked tokoguma inspect thermal 記録.csv` で集計できます。いずれも `REVIEW_ONLY` で、空の指摘一覧は安全性を保証しません。

<a id="pcb"></a>

## KiCadデータの確認

KiCad 9 の `kicad-cli`、標準の回路記号とフットプリントを用意し、専用ライブラリはプロジェクトと同じ位置に置きます。型番やピン割当を変更したら、BOM、基板の外形モデル、[PWR1の搭載座標](../src/tokoguma/onboard/pwr1_layout.csv)、配線も更新します。

```sh
uv run --locked python tools/export_pwr1.py
uv run --locked python tools/export_pdb1.py
```

各基板の `out/main/PWR1/` または `out/main/PDB1/` に検査結果と実装照合図ができます。回路図の変更時は出力されたPDFも確認して `electronics/` の該当基板のPDFを更新します。PDB1で生成されるGerberとドリルのZIPは裸基板の照合用です。部品調達、実装、書き込みや検査の指示は別に必要です。

<a id="jlcpcb-export"></a>

### JLCPCB用の実装データを生成する

上の2つの検査に続き、KiCad 9.0のPythonモジュール `pcbnew` が使える環境で実行します。Linuxでは既定で `/usr/bin/python3` を使います。別環境では `--kicad-python` にそのPythonのパスを指定します。Gerberの読み取りと図形計算用の依存関係はuvが個別に用意します。

```sh
uv run --no-project tools/export_jlcpcb.py
```

- `out/JLCPCB/r05/index.html` で[見積条件と調達状況](main/parts.md#jlcpcb)を確認できます。`PWR1-r05` と `PDB1-r04` の各3ファイルが入力用です。保管用の一括ZIP、回路図、実装図、調達表、検査値、SHA-256も出力します。実行してもメーカーへの送信は行いません。
- BOMの `jlcpcb` と回路図・基板の `LCSC Part #` を照合します。CPLは表裏ともGerberと同じ絶対座標のmm表記です。部品の外形図の中心を使い、回転角を0°以上360°未満に変換します。銅箔GerberのX2属性を読み、1番端子の位置と面を照合します。挿入部品を含め、直付け線、測定点、取付穴を除きます。実装機のライブラリとの角度差はプレビューで確認してください。
- PWR1のD1は、[専用フットプリント](../electronics/PWR1/TokogumaPower.pretty/DO-218AC_XFD11K.kicad_mod)の銅箔2か所と接続先、レジスト開口、端子1と放熱面の3×3分割ペーストを出力済みGerberで照合します。裏面のRS2はランドの間隔、LINK2・LINK2Bへの接続、レジストとペーストの開口を照合します。ステンシルの厚さと印刷量、ボイドの許容範囲は実装先と調整してください。
- KiCadの原本は保持します。PDB1のH9・H10は加工用の複製でØ13の非めっき内周に変換し、外形と非めっきドリルだけを差し替えます。両基板のシルク出力では標準フットプリントの線幅0.12、0.14 mmを0.15 mmにします。生成後に外形、穴、レジスト幅、パッド開口と印字の間隔、部品と基板端の距離、[SMD部品間隔表](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)の該当組合せを検査します。表にない組合せの0.2 mmはプロジェクトの検査下限です。
- [混載実装時の噴流はんだ付け](https://jlcpcb.com/blog/mixed-technology-pcb-assembly-combining-smt-and-tht)を想定し、表側のSMDと挿入部品の本体間隔、表裏でSMD本体とランドを囲む矩形から挿入部品のランド開口までを各2.5 mm以上とします。`review.json` の `print_mm` に面ごとの最小値と該当する部品を記録します。後付けの配線、取付穴、テストポイントは挿入部品の集計から除きます。治具の成立性やはんだ上がりは工場での確認が必要です。

#### 部品の在庫と実装枚数を変えて再計算する

`procurement/index.html` には[試作用の部品調達表](main/parts.md#pcb-sourcing)と照会文が入ります。通常の生成は[保存した在庫](../electronics/jlcpcb-stock.csv)と[販売品番](../electronics/supplier-parts.csv)を使います。最新の公開在庫で再計算するときは、以下を入稿データの生成後に実行します。出力先は毎回新しい名前にしてください。

```sh
python3 tools/jlcpcb_stock.py --out out/stock.csv
python3 tools/pcb_sourcing.py --stock out/stock.csv --pwr1 2 --pdb1 2 --out out/quote-both
python3 tools/pcb_sourcing.py --stock out/stock.csv --pwr1 2 --pdb1 0 --out out/quote-pwr
python3 tools/pcb_sourcing.py --stock out/stock.csv --pwr1 0 --pdb1 2 --out out/quote-pdb
```

1行目だけがJLCPCBの公開商品ページを読みます。送る識別情報は指定済みの部品番号です。取得日時はUTCで、候補数には商品ページの `overseasStockCount` を使います。メーカー・型番・区分と在庫の有無がページ内で一致しない場合は更新を中止します。見積画面の在庫、購入可能数、実装ロスは別に確認します。

2行目以降はオフラインです。`--stock` を省くと保存した在庫を使います。`--pwr1` と `--pdb1` は実装枚数で、0を指定した基板は集計から除きます。共用品は合算して比較し、個別照会に回す品番は実装数の全数を出力します。出力は新規フォルダだけに書き出し、入稿用ZIPは更新しません。見積資料を作っても部品の予約・照会・発注は行いません。

PWR1を含む場合はD2とU5のメーカー、型番、部品番号、実装面、フットプリントを照合します。`D2-ja.txt` は国内代理店向け、`pwr1-en.txt` はJLCPCBへの個別照会用です。U5の掲載数が必要数に達すると、個別照会文と販売店の見積用CSVからU5を外します。

## 公開資料を更新する

以下の手順では標準出力先 `out/main/` を使います。

1. `build` と `audit` を実行し、`uv run --locked python tools/update_docs.py` で部品表6点とブラウザー表示用の `body.js` を更新します。確認だけなら `--check` を追加します。
2. [Bambu Studio](https://bambulab.com/ja/download/studio) で造形ファイルを更新します。下記はLinux版AppImageの例です。実行ファイルを直接使う場合は `--profiles` で付属の `resources/profiles/BBL` を指定します。`--publish` は `docs/main/` の3MF、見積表とプレビューをローカルで更新します。スライスに用いた版は02.07.01.62です。

```sh
uv run --locked python tools/a1mini.py --studio /path/to/BambuStudio.AppImage --publish
```

3. BlenderとBashを用意し、`uv run --locked tokoguma guide` で組立画像を生成します。脚の組立図にもBlenderを使います。
4. 図面はReportLab 5.1.3 とIPAゴシックまたはIPA Pゴシックを使用します。Linuxでフォントの場所が異なる場合は各スクリプトの `--font` でTTFを指定します。

```sh
for name in fit_sheets leg_guide wiring_sheets inspection battery_rfq
do
  uv run --locked --with reportlab==5.1.3 python "tools/$name.py" || exit 1
done
```

電池パックの照会票は `battery_rfq.py` で日本語版と英語版を生成します。片方だけ出力する場合は `--out`（日本語）または `--en-out`（英語）で保存先を指定します。

5. 更新後の数値、図中の向きと穴位置、3MFの各面、PDFの縮尺を確認します。SVGや画像の位置は設計寸法の変更に応じて調整してください。

## 配布物を作る

機体の `audit` と `check`、両基板の出力、上記の資料更新が済んだら、次を実行します。

```sh
uv run --no-project tools/package.py
```

- `out/tokoguma-source.zip` はソース、KiCadプロジェクト、文書、3MF、ライセンスを収録した履歴なしのソース一式です。これだけを作る場合は `uv run --no-project tools/package.py --source-only` で、CADや基板の出力を省略できます。
- `out/tokoguma.zip` はソース、ライセンス、製作資料、CADを含みます。展開して `tokoguma/index.html` を開くと、ガイドとファイル一覧をオフラインで参照できます。展開後は `tokoguma/` で `sha256sum --check SHA256SUMS` を実行すると内容を照合できます。
- `out/shell.html` は単独で開ける閲覧用ファイルです。モデルの回転にはWebGL 2とgzip展開に対応したブラウザーが必要です。非対応環境では静止画で構造を確認できます。
- 収録するファイルは [公開ファイル一覧](../tools/public-files.txt) で指定します。ファイルを追加したら一覧を見直し、個別の測定値や取引先とのやり取りが含まれていないことを確認してください。このコマンドは外部への送信を行いません。

## 変更を提案する

機構の変更には、対象の部品名、寸法、影響する相手部品と再生成した図を添えてください。基板では、変更した回路、部品番号、BOM、ERC・DRCの結果をそろえます。造形結果を共有する場合は機種、材料、スライス条件と測定箇所を明記し、計算値と実測値を分けてください。
