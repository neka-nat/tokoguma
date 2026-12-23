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
| `tools/catalog/` ・ `tools/navi/` | [部品と工程の対応表](../tools/catalog.py)、[製作ナビの生成処理](../tools/navi/__init__.py)、画面と作業票のテンプレート |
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
| `bom/placements.json` | 機体の配置IDとGLBのノード、品目ID、使用数、工程IDの対応 |
| `analysis/` ・ `check/` ・ `templates/` | 計算値、干渉結果、計測用の空欄CSV。実測値は含まない |

### 3Dから品目と手順を引く

`build` は[脚](../src/tokoguma/leg.py)と[胴体の組立単位](../src/tokoguma/onboard/assembly.py)から `tokoguma.placements/1` を作ります。`audit` はCADの構成とGLBの全形状を読み直し、配置の重複・欠落、左右、数量、経路を検査します。`tools/package.py` は検査済みの配置表と公開資料を結合し、`out/catalog.json`、Web版、CAD同梱ZIPに同じカタログを出力します。

[配線表の生成処理](../tools/wiring.py)は `wire_stock.csv` と `terminations.csv` から `wiring.items` を生成します。W1は分岐前後の信号・接続点・線径を照合して連結します。`wiring.totals` はCANを2芯1対で数え、電池側の加工分と完成USBケーブルを除きます。W13は20 AWGを2本、`stock_mm` は仮切りです。`W13_pins.csv` の端末別経路をJ2とPD1に照合します。電源経路の感度解析は[W13の説明](main/power.md#w13-supply)を参照してください。

製作ナビの「資料一覧」→「ガイド」で「部品・組立カタログ JSON」と「3D配置表 JSON」を保存できます。`tokoguma.catalog/1` のファイルパスは `index.html` からの相対パスです。例えば、左前脚のロッドは次の順で参照できます。

1. `modelSha256` と `model` の内容を照合します。`occurrences[].geometry[].node` はこのGLB内でのみ有効です。選択状態の保存やリンクには `occurrences[].id` を使います。
2. `FL/rod/stud` は全ねじと両端のナットをまとめた配置です。`partIds` から `parts[].id` が `tie_rod` の行を引くと、仕様、機体1台分の数量、治具ファイル、参照先が分かります。`quantities` はこの配置で使う数量です。
3. `stepIds` の先頭が主な工程です。`steps[].id` が `rod` の項目には原文の見出し `sourceAnchor`、図、PDF、検査番号 `inspectionIds`、関連する配置 `focusIds` があります。工程から開くときは `defaultFocusId`、脚を指定したときは `focusByLeg` で対象の配置を選びます。例えば左後脚の胴体取付部は `attach` の `focusByLeg.RL` から引けます。
4. `parts[].stockIds` から `legStock[].id` を引くと、胴体に付ける前の脚に使う部材と注文コードが分かります。`source` は部品表1単位あたりの内訳、`perLeg.FL` は左前脚の必要数です。ロッド1組には全ねじ1本とナット2個を使います。複数の組に共通の座金などは、`legStock` の行ごとに1回だけ数えます。`extra` は治具・試験用の別枠です。`pack` が0の品目は販売単位の確認が必要です。

`bomOnly` は独立した形状を持たない品目です。必要空間などの `datum` と、相手側で計上する `pairedWith` 付きの配置は数量に加えません。基板上の部品は参照記号ごとに1点とし、同じBOM行の点数は `groupQty` で示します。基板一式とは別集計です。購入先は照合用の候補です。`cplChecked: false` のカタログにはJLCPCBの実装位置ファイルとの照合結果を含みません。

表示名と単位は `tools/catalog/parts.csv` と `scopes.csv`、購入候補は `links.csv` と `leg-stock.csv`、組立図と原文の対応は `steps.csv` にあります。型番を変えたら、購入先の仕様・入数を確認し、`linkedSpec` を新しい購入表の仕様に合わせます。工程の見出しを変えたら `heading` も更新します。`uv run --locked python -m unittest tests.test_catalog` で、配布物がない状態でも設計と対応表を検査できます。

## 回路の過渡解析

[回路シミュレーション](main/simulation.md)はCADの生成とは独立に実行できます。ngspiceとC11対応の `cc` を用意し、`uv run --locked python -m tools.spice` を実行すると、`out/spice/quick.html` に代表波形、`out/spice/index.html` に全波形、`out/spice.zip` に計算条件と結果がまとまります。K2の電流試験と中点監視、Piの読取周期・位相とU9の時計の感度、脚内の3軸の電源配線、[Pi給電の起動と過負荷](main/simulation.md#sim-pd)を含みます。検査対象と仮定は[計算条件](main/simulation.md#sim-run)を参照してください。再計算時は `--out out/spice-2` のように未使用の出力先を指定します。

[PDB1の保護動作](main/simulation.md#sim-efuse)を含める場合は、[TIが配布するモデル](main/simulation.md#sim-run)を指定します。次の例は標準条件にU2の波形を追加します。生成物にはメーカーのライブラリを含めません。

```sh
uv run --locked python -m tools.spice --jobs 2 --out out/spice-u2 --tps25944l /path/to/TPS25944L_TRANS.LIB
```

[繰り返し回生と電解コンデンサの負担](main/simulation.md#sim-ripple)は計算時間とメモリが増えるため分けています。`uv run --locked python -m tools.spice.burst --jobs 3` で `out/braking/` に条件別・部品別・パルス別の結果、`out/braking.zip` に入力回路と結果を保存します。各条件を2通りの刻みで比較します。数値の差が許容範囲を超えた場合は刻みを半分にし、再計算の理由を `run.json` に記録します。定格超過の判定が刻みによって変わると停止します。

各ディレクトリの `run.json` に入力ファイルのSHA-256と条件数、`steps.csv` に時間刻みを変えたときの数値差を記録します。各条件で使った回路は `decks/` にあります。

起動時のK2導通試験の[直流しきい値と電流の余裕](main/simulation.md#sim-window)は、`uv run --locked python -m tokoguma.onboard.contact` で確認できます。過渡解析に使う相関した誤差とは別に、各抵抗・電源・出力などの上下限を独立に組み合わせます。

`uv run --locked python -m unittest -v tests.test_spice` で配線と定数、波形の欠落、判定、波形表示と出力ファイルの回帰試験を実施します。Node.jsがある場合は、波形画面のJavaScriptの構文も確認します。環境変数 `TOKOGUMA_CHROMIUM` にChromeかChromiumの実行ファイルの絶対パスを設定すると、代表波形の通常起動例をヘッドレスで開き、表示内容も照合します。外部ツールのない環境では該当試験がスキップされます。結果を公開する前にスキップの有無を確認してください。

さらに、avr-gcc・avr-libc・libsimavrの開発用ヘッダとライブラリがある環境では、次のコマンドで[実機向けバイナリの照合](main/simulation.md#sim-avr)ができます。出力先を変えた場合は `SPICE` に絶対パスを指定します。通常のテストと分けて実行します。

```sh
make -C electronics/PWR1/firmware simulate SPICE="$PWD/out/spice"
make -C electronics/PWR1/firmware simulate-all SPICE="$PWD/out/spice" REPLAY_JOBS=4
```

<a id="measurements"></a>

## 電源と熱の計測記録

`analysis/pack_load_line.csv` は電池の開放電圧からJ1までの電圧降下、`pack_window.csv` はU13の上昇・下降しきい値、`pack_hold_up.csv` は孤立したJ1側の放電時間を示します。条件は[電池の適合条件](main/battery.md)と[PWR1の監視回路](../electronics/PWR1/README.md#pack-window)を参照してください。いずれも計算例です。

`build` が `out/main/templates/` に列名だけのCSVを作ります。記録は別のディレクトリにコピーして使い、計測器の帯域、同期間隔、精度、プローブの位置、基板の版と試験条件を[検査票](main/inspection.csv)に記入します。既存ファイルは上書きされません。列を更新したときは別の出力先で空欄CSVを再生成します。

- `power.csv` は時刻をµsで記録します。`bat_v` はJ1のPACK、`block_v` はQ1のドレイン、`ks_v` はR76を介したU1のCATHODE端子、`mid_v` はK1とK2の間、`pre_v` はK3の下流です。`bus_v`、`branch_v`、`kfe_v` は共通バス、分岐、脚の遠端です。Q1の両端は `block_v - bat_v`、U1の検出差は `ks_v - bat_v` で求めます。区間ごとに戻り線を識別します。
- PACKの測定上限（誤差込み）が42.0 Vを超える場合と、駆動中の測定下限が30.02 Vを下回る場合は要確認です。測定上限が駆動下限を割るか、測定下限がU13の過電圧判定の試算上限（約44.74 V）を超えた区間では、停止と再投入の操作順も点検します。この範囲内でもU13は作動し得ます。実際の判定、CLEAR_N、U7の出力は同期波形で確認します。
- `bat_a` と `branch_a` は電源から負荷を正とし、枝電流はヒューズを通る導体で記録します。`assist_a` はF7を通る電流、W11とRDの電圧・電流は抵抗で消費するときに積が正となる向きです。積算値は測定区間ごとに扱い、同じエネルギーを重複して足しません。
- 末尾5列は0か1です。`ts_open` はTS直列回路の開放、`stop` は停止要求、`drive` は実測した駆動給電状態、`reset`、`start` は各操作を表します。給電の解除から機械的な停止までは別に測ります。
- `thermal.csv` は時刻を秒、各温度を°Cで記録します。抵抗5個、温度スイッチ5個、板と基板、リレー、変換器、端子、電解コンデンサ、周囲を区別します。`leg.csv` は荷重、変位、関節の温度などを扱います。

`uv run --locked tokoguma inspect power --help` で指定方法を確認します。実際の電圧誤差上限を `--voltage-error-v`、許容サンプル間隔を `--max-gap-us`、事前に定めた遮断時間の評価には `--stop-limit-us` を指定します。温度は `uv run --locked tokoguma inspect thermal 記録.csv` で集計できます。いずれも `REVIEW_ONLY` で、空の指摘一覧は安全性を保証しません。

<a id="pd-records"></a>

### Pi 5の給電と一次ヒューズを別々に記録する

[検査票のA欄](main/inspection.pdf#page=4)に測定位置、測定誤差と温度条件を残します。一次側のVB、二次側のPD_RTN、USB側の測定器を介して絶縁を短絡しないでください。電圧・電流はV・A単位です。各CSVの時刻 `t_us` は単調増加とし、冷間・温間を別々に記録します。

| 記録 | 内容 |
|---|---|
| `pd.csv` | 1起動分。先頭は`pd_5v5a=0`とします。W13のPD1端電圧 `pd_in_v` と入力電流 `w13_a`、USB-C送端 `port_v` とブリッジを通した負荷端 `pi_v`、負荷電流 `usb_a`。電流は負荷向きを正にする |
| `pd_5v5a` と `full_load` | それぞれ0・1。前者はPDアナライザで**実際に成立した**5 V・5 A契約の期間、後者は模擬負荷で5 Aを要求した区間。契約前から記録し、契約成立を記録した後に負荷を上げ、切断前に記録を終える |
| `pd-temp.csv` | 5 A連続負荷中の低速記録。秒単位の`t_s`、`usb_a`、`pd_5v5a`、周囲、U1ケース、U2上面、J2、W13被覆、KF301、PD1の高温箇所、USBブリッジ両端の温度（°C）を同時に記録 |
| `u2.csv` | 二次側の立上り前から模擬負荷をかけるまでの1回分。TP4基準の`tp6_v`（U1出力）、`tp3_v`（U2通過後）、`tp5_v`（高インピーダンス測定）、PD1端子間`pd_in_v`、実測`w13_a`、負荷指令`full_load`を同期する。時刻はµs |
| `f5.csv` | 一次側で投入前の無電圧・無電流から整定までを1回分。`u1_in_v` はPDB1のU1入力、`f5_a` はF5からW12へ向かう電流。投入の縁を捉えられる帯域と記録間隔が必要 |

```sh
uv run --locked tokoguma inspect pd pd.csv --voltage-error-v 0.015 --current-error-a 0.025 --max-gap-us 10 --min-load-s 1
uv run --locked tokoguma inspect pd-temp pd-temp.csv --temperature-error-c 2 --current-error-a 0.025 --max-gap-s 1 --min-load-s 1800
uv run --locked tokoguma inspect u2 u2.csv --voltage-error-v 0.015 --current-error-a 0.025 --max-gap-us 1
uv run --locked tokoguma inspect f5 f5.csv --voltage-error-v 0.05 --current-error-a 0.1 --max-gap-us 0.1
```

数値は引数の例です。誤差上限は使用する各プローブの最大値、間隔は許容する欠測幅、負荷時間は試験の要求値に置き換えます。1秒の過渡記録と30分の温度記録はコマンドの例です。試験時間だけでは熱平衡を判定できません。

- `pd` は契約と負荷指令の順序、誤差を含めたUSB両端の電圧（4.80 V超～5.25 V以下）、W13の電流と負荷中の降下を調べます。連続時間は指令、契約、実測値が5 Aと誤差内で一致する区間で数えます。欠測をまたいで足しません。U2の電流はC4の充放電分がW13と異なるため、起動・遮断はU2側でも照合します。PD1の入力を大きく、出力を小さく見積もった瞬時効率が計算の仮定85%を下回れば記録を見直します。容量の充放電や測定の時間ずれがあると実際の効率とは異なります。
- `pd-temp` は負荷の連続時間、実測最高温度と各時刻の周囲との差の最大値を集計します。欠測や契約の中断も検出します。誤差を含めて[U1のケース110 °C](https://recom-power.com/pdf/Powerline_DC-DC/RP50-AW_datasheet.pdf#page=6)、[UL1007の80 °C](https://iq.ul.com/awm/stylepage.aspx?style=1007)に達すれば要確認です。表面測定から導体温度や接合温度は分かりません。PD1、U2、コネクタなどの個別上限や安定の判定は別途必要です。
- `f5` は実測電流の二乗と、絶対値に誤差上限を足した電流の二乗をそれぞれ台形積分します。記録全体が対象で定常分は差し引きません。投入前の記録、入力18 V到達後の低下と終端の電流を確認します。立上り途中の記録欠落、未整定、帯域不足や飽和は別途点検します。[F5の反復パルスの目安](main/simulation.md#sim-pd)と溶断値は合否基準には使えません。
- `u2` は誤差を引いたTP6・TP3が11 V以上になる最初の標本、TP3がその後9 V未満になる最初の標本、再び11 V以上になる標本を記録します。11 Vと9 Vは[波形の比較](main/simulation.md#sim-efuse)用です。U2固有の作動電圧や動作時刻は確定できません。TP5を電流に換算せず、W13の独立測定からピークの時刻と下限試算3.202 A以上の最長区間を確認します。監視電圧の範囲は[TI資料6頁](https://www.ti.com/lit/ds/symlink/tps25944l.pdf#page=6)を参照してください。PD契約、負荷電流、保護がラッチしたかは別途照合します。
- 集計は `REVIEW_ONLY`。終了コード1は要確認、2は入力不備です。0でもPD交渉の正しさ、接点温度、保護動作や電源の連続定格を保証しません。

<a id="pcb"></a>

## KiCadデータの確認

KiCad 9 の `kicad-cli`、標準の回路記号とフットプリントを用意し、専用ライブラリはプロジェクトと同じ位置に置きます。初回起動時に標準のシンボルライブラリとフットプリントライブラリを登録してください。GUIを使わない環境ではKiCad 9に付属する `template/sym-lib-table` と `template/fp-lib-table` を、標準ライブラリを参照できるユーザー設定の `9.0/` に用意します。既存の設定がある場合は上書きせず、参照先を確認します。

型番やピン割当を変更したら、BOM、基板の外形モデル、[PWR1の搭載座標](../src/tokoguma/onboard/pwr1_layout.csv)、配線も更新します。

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

- 以前の出力先に別のファイルがある場合は、`--out` に新しいディレクトリを指定してください。入稿用のZIPには今回生成したファイルとライセンスが入ります。
- `out/JLCPCB/r06/index.html` で[基板仕様と実装点数](main/parts.md#jlcpcb)を確認できます。`PWR1-r05` と `PDB1-r06` の各3ファイルが入力用です。保管用の一括ZIP、回路図、実装図、調達表、検査値、SHA-256も出力します。実行してもメーカーへの送信は行いません。
- `PDB1-order.html` に全数と分業の指定をまとめます。[追加の検査](../tools/pdb1_order.py)では全110点のうちU1と4本の電解だけを除く105点のBOM・CPL、後工程の5点、J2の4ランドと極性を照合します。分ける場合も基板は同じGerberです。
- `PDB1-quantities.csv` は見積もり用です。全33品種について1・2・5枚の正味数を示します。全数実装は `Full assembly`、分業は `Split assembly` を参照します。予備や包装単位は別途確認し、実装用BOMには各案の専用ファイルを使います。
- BOMの `jlcpcb` と回路図・基板の `LCSC Part #` を照合します。CPLは表裏ともGerberと同じ絶対座標のmm表記です。部品の外形図の中心を使い、回転角を0°以上360°未満に変換します。銅箔GerberのX2属性を読み、1番端子の位置と面を照合します。挿入部品を含め、直付け線、測定点、取付穴を除きます。実装機のライブラリとの角度差はプレビューで確認してください。
- PDB1のU2は周辺20端子の銅箔とレジスト開口を幅0.25 mmにし、幅0.20 mmのペーストを独立に指定します。[部品面の注意点](../electronics/PDB1/README.md)の通り、J2とU2で異なるステンシル厚と、露出パッドの接合・検査方法を実装先と確認します。銅箔に合わせてペーストを広げないでください。
- [製造データの検査](../tools/export_pdb1.py)は各開口の面積を側壁面積で割り、段付き案で0.66を下回るものを検出します。開口の外接矩形と段差との距離の目安は薄い側2.0 mm、厚い側0.65 mmです。最小値と開口数は出力先の `review.json` の `stencil` に記録します。入稿用ZIPのペースト層も日時を除いて照合します。実装先での補正や転写量は別途確認します。
- PWR1のD1は、[専用フットプリント](../electronics/PWR1/TokogumaPower.pretty/DO-218AC_XFD11K.kicad_mod)の銅箔2か所と接続先、レジスト開口、端子1と放熱面の3×3分割ペーストを出力済みGerberで照合します。裏面のRS2はランドの間隔、LINK2・LINK2Bへの接続、レジストとペーストの開口を照合します。ステンシルの厚さと印刷量、ボイドの許容範囲は実装先と調整してください。
- KiCadの原本は保持します。PDB1 Rev 0.6のJ2は表側SMDで、中心 (170, −107)、回転0°、1番 (168, −101.75) と (168, −111) を検査します。H9 (129, −144) とH10 (160, −139) は加工用の複製でØ13の非めっき内周に変換し、外形と非めっきドリルだけを差し替えます。両基板のシルク出力では標準フットプリントの線幅0.12、0.14 mmを0.15 mmにします。生成後に外形、穴、レジスト幅、パッド開口と印字の間隔、部品と基板端の距離、[SMD部品間隔表](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)の該当組合せを検査します。表にない組合せの0.2 mmはプロジェクトの検査下限です。
- [混載実装時の噴流はんだ付け](https://jlcpcb.com/blog/mixed-technology-pcb-assembly-combining-smt-and-tht)を想定し、表側のSMDと挿入部品の本体間隔、表裏でSMD本体とランドを囲む矩形から挿入部品のランド開口までを各2.5 mm以上とします。`review.json` の `print_mm` に面ごとの最小値と該当する部品を記録します。後付けの配線、取付穴、テストポイントは挿入部品の集計から除きます。治具の成立性やはんだ上がりは工場での確認が必要です。

製造を依頼する前に、[部品確認の手順](main/parts.md#pcb-sourcing)に沿って `sourcing.csv` と実装先の部品リストを照合してください。空欄の部品も実装対象です。

## 公開資料を更新する

以下の手順では標準出力先 `out/main/` を使います。

1. `build` と `audit` を実行し、`uv run --locked python tools/update_docs.py` で部品表6点とブラウザー表示用の `body.js` を更新します。確認だけなら `--check` を追加します。
2. [Bambu Studio](https://bambulab.com/ja/download/studio) で造形ファイルを更新します。下記はLinux版AppImageの例です。実行ファイルを直接使う場合は `--profiles` で付属の `resources/profiles/BBL` を指定します。`--publish` は `docs/main/` の3MF、見積表とプレビューをローカルで更新します。スライスに用いた版は02.07.01.62です。

```sh
uv run --locked python tools/a1mini.py --studio /path/to/BambuStudio.AppImage --publish
```

   左前脚用には `out/main/tooling/tokoguma-FL-A1-mini.3mf` を別に生成します。J04・J03と脚の4部品を各1個ずつ配置し、6面を再スライスします。`tooling/bom/FL-print.csv` にスライス見積もり、3MFと各STLのSHA-256を記録します。出力は編集用プロジェクトです。

3. BlenderとBashを用意し、`uv run --locked tokoguma guide` で組立画像を生成します。脚の組立図にもBlenderを使います。
4. 図面はReportLab 5.1.3 とIPAゴシックまたはIPA Pゴシックを使用します。Linuxでフォントの場所が異なる場合は各スクリプトの `--font` でTTFを指定します。

```sh
for name in fit_sheets leg_guide wiring_sheets inspection
do
  uv run --locked --with reportlab==5.1.3 python "tools/$name.py" || exit 1
done
```

5. 更新後の数値、図中の向きと穴位置、3MFの各面、PDFの縮尺を確認します。SVGや画像の位置は設計寸法の変更に応じて調整してください。

<a id="distribution"></a>

## 配布物を作る

機体の `audit` と `check`、両基板の出力、上記の資料更新が済んだら、次を実行します。作業票にはIPAゴシックを使います。必要なら `--font /path/to/ipag.ttf` を指定してください。配布処理はローカルで完結します。

```sh
uv run --no-project tools/package.py
```

- `out/tokoguma-source.zip` はソース、KiCadプロジェクト、文書、3MF、ライセンスを収録した履歴なしのソース一式です。これだけを作る場合は `uv run --no-project tools/package.py --source-only` で、CADや基板の出力を省略できます。
- `out/tokoguma.zip` はオフライン用です。すべて展開して `tokoguma/index.html` を開きます。`guide.html` は従来の製作ガイド、`fl.html` は左前脚の作業画面です。`offline/` はブラウザーがローカルファイルを直接読めないときに使うため、同じ場所に残してください。
- `out/web/` は静的なWebサイトです。`out/tokoguma-web.zip` はこのディレクトリの中身だけを収録し、ZIP直下に `index.html` があります。Web版とオフライン版ともに `index.html` のあるディレクトリで `sha256sum --check SHA256SUMS` を実行すると内容を照合できます。
- `out/shell.html` は単独で開ける閲覧用ファイルです。モデルの回転にはWebGL 2とgzip展開に対応したブラウザーが必要です。非対応環境では静止画で構造を確認できます。
- 収録するファイルは [公開ファイル一覧](../tools/public-files.txt) で指定します。ファイルを追加したら一覧を見直し、個別の測定値や取引先とのやり取りが含まれていないことを確認してください。`uv run --locked python -m unittest tests.test_public tests.test_catalog tests.test_navi` で収録対象とソースの整合性を検査できます。

### 製作ナビを開く

[公開版の製作ナビ](https://neka-nat.github.io/tokoguma/)では、選択した部品・工程をリンクで共有し、原本のCADや部品表を個別に保存できます。基板の設計ファイルや製造用の一式は配信対象に含めていません。

Web版は `out/web/` だけをHTTPで配信します。手元で試すには次を実行し、`http://127.0.0.1:8000/` をブラウザーで開きます。相対パスを保てばサブディレクトリにも置けます。再生成時は既存の `out/web/` を照合し、追加や変更がある場合は置き換えを中止します。

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory out/web
```

両方のZIPを作った後、ChromeまたはChromiumがあれば、次のコマンドで展開後の操作を確認できます。実行ファイルのパスは環境に合わせます。テストは一時フォルダーで動作し、外部サイトへのアクセスを遮断して、検索、部品リンクの再読込、実装図への移動と復帰、CSVの表示と保存、測定記録の復元を試します。

```sh
uv run --no-project tests/check_navi.py --browser /usr/bin/chromium
```

| 開きたい場所 | `index.html` と同じ場所からのリンク |
|---|---|
| 左前脚のロッドと組立手順 | `index.html#view=FL&part=FL/rod/stud&step=rod` |
| 電源基板のD2と実装図へのリンク | `index.html#view=PWR1&part=power/PWR1/D2` |
| 上蓋のSTARTとRESET | `index.html#view=cover&part=cover/start` ・ `index.html#view=cover&part=cover/reset` |
| 左前脚の芯間測定 | `fl.html#page=inspect&sub=M05` |
| 原文とCAD一覧 | `guide.html#models` |

3D表示にはWebGL 2とgzip展開に対応したブラウザーが必要です。3Dが使えないときも部品検索、図、手順を参照できます。表示用メッシュは選択のために部品単位でまとめています。製作には原本のCADと図面を使ってください。

両方の版で、製作ナビ、左前脚の作業画面、カタログ、図面と加工データは共通です。Web版では、カタログが参照するMarkdownの文書間リンクを `guide.html` の該当箇所へ向けています。ソース一式を含むオフライン版では原文をそのまま収録します。

左前脚の進捗と測定値はブラウザー内に保存します。別の端末や展開先へ移すときは、同じ設計版のJSONを読み込んでください。記録には氏名や所見が含まれるため、共有前に内容を確認してください。空欄の作業票は `output/pdf/tokoguma-FL-workbook.pdf` にあります。

### GitHub Pagesに配置する

配信元は `gh-pages` ブランチの直下（`/`）です。`out/web/` の中身だけを配置し、直下に空の `.nojekyll` を置きます。`index.html` と `SHA256SUMS` は同じ階層です。作業ディレクトリ全体や配布ZIPはコピーしません。

更新時は `out/web/` で `sha256sum -c SHA256SUMS` を実行し、配置先に旧版のファイルが残っていないことも確認します。公開後は部品への直リンクを再読み込みし、3D表示、組立手順、購入先、CSVとSTEPの保存を確認します。

## 変更を提案する

機構の変更には、対象の部品名、寸法、影響する相手部品と再生成した図を添えてください。基板では、変更した回路、部品番号、BOM、ERC・DRCの結果をそろえます。造形結果を共有する場合は機種、材料、スライス条件と測定箇所を明記し、計算値と実測値を分けてください。
