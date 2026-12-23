# 部品のそろえ方

[機体](../../guide.html#guide-about) ・ [3Dプリント](../../guide.html#guide-printing) ・ [組立手順](../../guide.html#guide-assembly) ・ [電源](../../guide.html#guide-power) ・ [電池の適合条件](../../guide.html#guide-battery)

最初は試験片と相手部品を用意し、寸法を確かめてから同じものを必要数そろえます。記載の型番は設計に使った候補です。購入時に現行図面、仕様、入手性を確認してください。電池と基板は仕様確認と見積もりの段階です。

## どの表を使うか

| 入手方法 | 1台分の一覧 | 見方 |
|---|---|---|
| 購入 | [購入表 74項目](purchases.csv) | `id` が部品の識別子、`qty` が個数または組数。複数部品をまとめた行は仕様欄も読む |
| 造形・切削・板加工 | [製作部品表 18種類](parts.csv) ・ [加工穴表](machining.csv) | `print` は9種類20個、`cut` は金属座などの切削品3種類16個と平板6種類11枚 |
| 基板製作・実装 | [PWR1のBOM](../../electronics/PWR1/bom.csv) ・ [PDB1のBOM](../../electronics/PDB1/bom.csv) | 購入表のPWR1とPDB1の内訳。実装済みで入手する場合は実装部品を重複して購入しない |
| 配線 | [線材表 52区間](wire_stock.csv) ・ [端子表 134行](terminations.csv) | 導体ごとの長さと両端の信号。USBは完成ケーブルで1行 |

予備、工具、試験用の支持台、治具、試験片は別枠です。購入表の `review` 欄に、代替部品を選ぶ際の確認点を記載しています。単位は特記のない限りmmです。

<a id="frame-parts"></a>

## 胴体から作る場合

[ミスミの20角材](https://jp.misumi-ec.com/vona2/detail/110302683830/)で5シリーズ、長さ236、両端タップ加工TPWを選び、型番と図面を照合します。ナットは同じ5シリーズの[先入れ短めタイプ](https://jp.misumi-ec.com/vona2/detail/110302246850/)です。先に2本とナット・中央ねじ2組で[試験片](../../guide.html#trial)を確認できます。この分は1台分の数量に含まれます。

| 購入表ID | 1台分 | 確認する箇所 |
|---|---|---|
| `hfs` | `HFS5-2020-236-TPW` ×4 | 20角、溝幅6、両端M5深さ15。長さ、直角度、実際に使えるねじ深さ |
| `slot5` | `HNTJ5-5` ×4 | [各角材に1個ずつ](frame_slots.csv)。両端をふさぐ前に挿入 |
| `end_fix` | ボタンM5×16と[旧JIS平座金](https://www.ikekin.co.jp/products/2291/) 5.5×12×0.8を各8 | 端面。頭径9.5、高さ2.75以内、座ぐりØ12.6深さ4 |
| `join_fix` | ボタンM5×12と平座金5.3×10×1を各4 | 中央。厚さ3の段2枚を重ねる |
| `deck_fix`、`deck_fix_short` | M3×25、M3インサートL5.7を各3、M3×22、M3インサートL3.5を各1 | デッキの側面。右前だけ短い組を使い、PD1との干渉を避ける |
| `hub_mount`、`imu_mount` | M3×6とM3インサートL5.7各4、M2.5×5とM2.5インサートL4各4 | デッキ上のHubとIMU |
| `pi_mount` | [Harwin R25-1001602](https://www.harwin.com/products/R25-1001602)、M2.5×10、M2.5×5を各4 | 支柱は両メス16 mm。PD1とPiを共締め。付属品と重複しないよう照合 |
| `pwr_post`、`pwr_floor` | 絶縁M3両メスL6、上M3×4、下M3×6を各6 | PWR1。一体床に固定し、上下のねじ先を照合 |
| `pdb_insert`、`stack` | M3インサートL3.5、絶縁座、片オス支柱L32、上M3×8を各4 | PDB1から放熱板まで。取付座の厚さ3.55、圧入とねじ先の余裕 |
| `belt`、`edge` | 幅18・厚さ1.5の調整式ベルト2本、18×50×1の保護パッド4枚 | トレー用。バックル保持、ほつれ、擦れをダミーで確認 |

インサートは公称長で選んだ候補です。外径、指定下穴、ボスの肉厚、圧入時の変形と引抜き強度を確認してから数量を確定します。寸法が異なる場合はモデルの下穴も変更してください。

## 先に左前脚と現物照合に使うもの

| 部位 | 左前脚 / 機体全体 | 共通化と照合項目 |
|---|---|---|
| 駆動 | RS02 3 / 12台 | 摩擦・ガタ、出力PCD、ピン出代、ねじ有効深さ、端子、FWと定格条件を記録 |
| リンク | [THK PHS6](https://tech.thk.com/en/products/pdf/en_a23_006.pdf) 2 / 8個、[大阪魂 平先全ねじ M6×1 L140（42198003）](https://www.monotaro.com/p/4219/8003/) 1 / 4本 | 既成長をそのまま使用。右ねじを両端各10 mmねじ込み、治具J02で芯間180 mmとロックを確認。首振り範囲と潤滑、ナット高さを照合 |
| 膝クランクの締結 | [東工舎 SSS ボタンM4×14](https://www.tsurugacorp.co.jp/shop/g/gA000100T0040014000/) 6 / 24本 | M02座ぐり深さ3.3と一組。外径8、厚さ0.8の座金、首下R、許容軸力、工具を照合 |
| リンクピン | [NBK SBSM-M5-6-10](https://www.nbk1560.com/products/machine_element/adjustbolt/SBSM/SBSM-M5-6-10/) 2 / 8本 | 平滑部Ø6×10、ねじ部M5。球幅9と厚さ1.6の座金を組み、肩の当たり、掛かり長、緩みを確認 |
| 膝軸 | [NTN 608ZZ](https://www.ntn.co.jp/japan/products/catalog/pdf/8701.pdf#page=17) 2 / 8個、内輪用8×12×4カラー1 / 4個 | 外側シムを[0.5](https://www.iwata-fa.jp/products/shim_spacer/detail?code=RF008012050&ids=020101)＋[1.0](https://www.iwata-fa.jp/products/shim_spacer/detail?code=RF008012100&ids=020101)に統一。内側も0.5。厚さは実測で選別 |
| 足 | [NOK RE4008A5](https://lp.nok.co.jp/rs/875-KFG-767/images/519_Vibrationrubber_J.pdf#page=30) 1 / 4個 | 入手先と図面のあるゴム部品を候補に指定。接地球半径10は仮定。床面との摩擦、摩耗、沈込み、引抜きを試験 |

左前脚の数量は機体全体に含まれます。現物照合に使った部品を再使用する場合は、[本体購入表](purchases.csv)から使用可能な数量を差し引きます。

<a id="process"></a>

## 治具・試験片と機械加工

`out/main/tooling/bom/parts.csv` に組立用の5点をまとめました。治具のSTEP・DXF・STLは `out/main/tooling/`、機体部品は `out/main/` の下にある `step/parts/`、`dxf/`、`stl/` に分かれます。J02のピンは別途用意します。

単位はmmです。`parts.csv` は製作数、[加工穴表](machining.csv) はM01～M03の穴表です。**穴表のX・Z・Yは単品STEPと同じ座標**で、加工する面から反対の面へ `from_y_mm` → `to_y_mm` の向きです。タップのCAD穴はねじ外径相当です。下穴径、リーマ代、公差、表面処理、工具逃げは加工先と決めます。

| 部品 | 図面上の要点 | 現物で決めること |
|---|---|---|
| J02 | アルミt8、Ø6ピン2本、芯間180 | ピンの実径と直角、芯間の実測値。ロッド長の基準 |
| J03 | M01ポケット、608座、M3とM6の止まり穴、M03の受け、M8通し穴をまとめた試験片 | 同じ造形条件で乾燥・吸湿・温度による変化を記録。横向き穴、圧入時の周囲肉厚は本体でも再確認 |
| J04 | 大腿中央を60切り出し、本体と同じ向きで造形 | 空洞の最大幅11、高さ10。両肩を45°で絞り、天井幅3。天井の垂れ、層間の割れ、外壁厚、質量を測定。空洞を閉じる前に積層プレビューも確認 |
| J05・J06 | 造形面12・13。共通ボディ左右の重ね継ぎ | 幅5.1のガイド、段の厚さ、M5×12と溝底の隙間を[原寸図の11枚目](fit.pdf#page=11)で確認 |

### 金属部品を加工する

[CADの生成方法](../../guide.html#guide-development)に従い、見積先に単品STEP、数量、材質、[加工穴表](machining.csv)を渡します。M01は8個、M02とM03は各4個です。M04は4枚、板金用のDXFも使えます。寸法公差や仕上げは相手部品を測って指定してください。

| 部品 | 図面上の要点 | 現物で決めること |
|---|---|---|
| M01 | A6061-T6候補。Ø29.5×3の凸部を含む厚さ10.2。外径46、二面幅41。PCD40のM3×0.5タップ4個 | 大腿用・隔壁用共通。外周と平面で荷重を受ける。相手の二面幅41.10は仕上げ目標。ねじで樹脂を引き寄せて圧入しない |
| M02 | A6061-T6候補。クランク半径40、腕厚9。ロッド穴はM5×0.8通しタップ、M4の座ぐりØ9×3.3 | ピン穴と座ぐりが投影上重なる。穴底間は公称2.8。工具先端の形状と加工誤差を含めた最小肉厚、面圧と疲労を確認 |
| M03 | 鋼のレバー受け。二面幅14、つば厚3、Ø10×5.9、M5×0.8通しタップ | 外側から下腿に挿入。腕厚9に対して全長8.9。つばと樹脂の段差、座面の沈み込み、空転を確認 |
| M04 | アルミt1。外ヨークの平面に当て、KFEの9穴とブリッジの6穴を一枚で受ける。上に配線逃げ、下に放熱片 | 平面度、接触面、導電部との絶縁、ねじの掛かりを確認 |

**出力面は3軸とも同じ穴配列です。** PCD24にØ4.1の通し穴6個とØ4の平底穴3個。ピンはØ4×10で、RS02の穴深さはモデル上5.5、M01・M02は5.4。モータからの出代が5.0なら残りはモータ側0.5、受け側0.4です。穴底に突き当てて出代を決めると、反対側の掛かりが変わります。ピン保持、3本同時の位置精度、面の密着、凸部外周の薄肉部を検査します。

| 箇所 | 1脚分の締結 | 呼び長さから計算した相手への入り量 |
|---|---|---|
| HAA・HFE出力 → M01 | M4×16各6本、外径8の座金t0.8 | 16 − 10.2 − 0.8 ＝ 5.0 |
| KFE出力 → M02 | SSSボタンM4×14を6本、同じ外径と厚さの座金 | 14 − 8.2 − 0.8 ＝ 5.0 |
| M01の保持 | 隔壁側M3×16、大腿側M3×10を各4本。外径6の座金t0.5 | 隔壁側4.7、大腿側4.5 |
| モータ固定面 | ボタンM3×10を各9本 | 頭下の積層3.1に対して6.9。KFEはM04込み |

入り量は公称値です。[RS02のSTEP][motorstep]のØ3.3部は深さ約6 mm、[仕様図 p.10][spec]はM4深さ7 MINの記載です。RS02のねじ深さ、面取り、不完全ねじ、底付き、ねじの強度区分と首下R、潤滑、緩み止め、樹脂のクリープを確認し、実物ごとに締付条件を決めます。M02は頭径7.5、頭高2.6±0.15、六角二面幅2.5を仮定します。ねじ頭と大腿のすき間も確認してください。

### 板材を切り出す

- `M04` は上記の4枚、`liner` は電池用絶縁緩衝材t2を1枚です。
- `spreader` はアルミt4を1枚、`screen_side` と `screen_end` は耐熱絶縁板t1.6を各2枚、`guard` は耐熱絶縁板t2を1枚使います。[放熱板](fit.pdf#page=4)と[上蓋](fit.pdf#page=5)の穴、爪と溝、角の仕上げ、熱の影響を照合します。熱源の周りはPETGで代用しないでください。

## 専用基板と電池を見積もる

[![下段PWR1。手前が機体右。リレー3個、分岐用の電解コンデンサ4個と上段への配線](img/pwr1_plan.png)](../../guide.html#guide-pwr1)

機体には各基板を1枚使います。実装を委託する場合は、基板ごとに回路図、KiCadプロジェクト、BOMをそろえ、必要数と実装面を指定します。**見積もりと製造承認は分けてください。** [基板データの出力手順](../../guide.html#pcb)で生成するファイルには、単独では実装に使えないものがあります。

| 取付位置 | 基板と実装範囲 | 受入と分担 |
|---|---|---|
| 下段 | [PWR1 Rev 0.5](../../guide.html#guide-pwr1) 4層、表面実装190点、挿入18点、別に直付け線6組 | [原寸3枚目](fit.pdf#page=3)。K1～3、RS1・RS2、F1～7、補助電源、逆流抑制、予備充電、監視と書込み用ヘッダ。リレー端子・ヒューズ・引留め・裏面の突き出し・重量のある部品の振動対策を確認 |
| 中段 | [PDB1 Rev 0.6](../../guide.html#guide-pdb1) 2層、表面実装104点、挿入6点、別に直付け線12組 | [原寸1・2枚目](fit.pdf)。脚別放電と絶縁12 V。C106～406の極性、U1単出力版、U2露出パッドとJ2の向きを照合。単体評価なら `PDB1-population.csv` の `M1_only` が左前24点、`12V_only` が制御14点 |
| 制御デッキ | [PD1](../../guide.html#w13) 1台 | PDB1外付け。Pi 5と付属USB-Cブリッジの組合せで5 V・5 A契約と連続負荷を確認 |

- 電池は `DNK-LTB10S1PC21P45B` の **20 A・110×30×143 mm** 仕様が第一候補です。[電池の適合条件](../../guide.html#guide-battery)に沿ってBMS、主ヒューズFMAIN、出力停止、W10の電池側ハーネス、指定充電器を確認します。メーカーによる適合確認は済んでいません。
- PWR1の[起動時の確認回路](../../guide.html#k2-check)はRev 0.5の監視コードと組にします。R98～105は各30 Ωです。
- 予備充電用W11は [LPS0300H4R70JB](https://www.vishay.com/docs/50052/lps300.pdf) 4.7 Ωを1個、各脚の回生用RD1～4は [LPS0300H2R00FB](https://www.digikey.jp/ja/products/detail/vishay-sfernice/LPS0300H2R00FB/10719698) 2 Ωを4個。外形が同じなので抵抗値で識別します。M4丸端子はW11用16 AWGが2個、RD用14 AWGが8個です。端子ねじ・ブーツと固定ねじ・接触材の付属範囲を確認します。
- 放熱板の表に103JT-025を1個、裏に常閉の [67L060](https://www.digikey.com/en/products/detail/sensata-airpax/67L060/1631971) を5個使います。**温度上昇で開く型**を指定し、絶縁性の熱伝導接着材とリード用の絶縁スリーブを用意します。
- [PDB1部品表](../../electronics/PDB1/bom.csv)にはJ1側のW12、[W13の赤・黒線](../../guide.html#w13)を記載。PWR1側のW12、W16・W18・W19、Piの共用ハウジングと別売端子8個は[本体購入表](purchases.csv)に含めます。J9はXHP-7。J10の3・4番は空けます。SM3の共通線はハウジングから25 mm離して絶縁分岐します。

見積先には両面の表面実装、挿入部品、直付け線、支給品、書き込み、検査をどこまで含めるか伝えてください。代替部品には型式、外形、定格と変更箇所の提示を求め、コネクタの相手側とケーブル加工を別項目にすると照合しやすくなります。

<a id="panel-switches"></a>

### START・RESETの押ボタンをそろえる

旧指定の緑 `MB2011SS1G01-CF` と黒 `MB2011SS1G01-CA` は[NKKの生産終了通知（Contact 400）](https://www.nkkswitches.eu/documents/engineering/changenotices/CONTACT400_EU.pdf)の対象です。以下は**図面と定格で選んだ代替候補で、実機未確認**です。上蓋の2か所に同じ本体を使い、色は別売キャップで指定します。赤い停止ボタンは別系統です。

| 部品 | 1台分 | 販売候補 |
|---|---:|---|
| [NKK MBN15SS4G01](https://www.nkkswitches.com/products/pushbutton-switches/mbn/mbn15ss4g01) 金接点、はんだ端子、モーメンタリ | 2個 | [Mouser 633-MBN15SS4G01](https://www.mouser.jp/ProductDetail/NKK-Switches/MBN15SS4G01) ・ [DigiKey MBN15SS4G01](https://www.digikey.jp/ja/products/detail/nkk-switches/MBN15SS4G01/20838621) |
| [START](https://neka-nat.github.io/tokoguma/index.html#view=cover&part=cover/start)用 AT407F 緑、Ø10ねじ込み | 1個 | [RS 181-7249](https://jp.rs-online.com/web/p/push-button-caps/1817249) |
| [RESET](https://neka-nat.github.io/tokoguma/index.html#view=cover&part=cover/reset)用 AT407A 黒、Ø10ねじ込み | 1個 | [DigiKey AT407A](https://www.digikey.jp/ja/products/detail/nkk-switches/AT407A/1050328) |
| AT507M 回り止め、メートル用 | 2枚 | [DigiKey AT507M](https://www.digikey.jp/ja/products/detail/nkk-switches/AT507M/1046046) |

[NKKの外形図 C75～C78](https://www.nkkswitches.com/pdf/MBN_PushbuttonSections_DP.pdf#page=4)で **S4＋AT507M** の取付穴を確認します。主穴Ø6.5とキー穴Ø2.2の中心間は6.5 mmで、[上蓋の原寸図](fit.pdf#page=5)と同じです。インチ用S1＋AT507Hは中心間6.1 mmです。標準のナット2個と歯付き座金1枚は本体ごとに付属します。キャップ付き品や銀接点のW仕様と取り違えないでください。

PWR1の各入力は公称5 V、R44・R45が各10 kΩで、押下中の定常電流は約0.5 mAです。[金接点の抵抗負荷範囲](https://www.nkkswitches.com/pdf/MBN_PushbuttonSections_DP.pdf#page=1)内ですが、C38・C39各100 nFの放電時のピーク電流はこの計算では決まりません。[上蓋の組立](../../guide.html#panel-wiring)で無通電の導通と端子の逃げを確認し、接点の過渡電流、チャタリング、温度、振動への適合は別途評価してください。

<a id="jlcpcb"></a>

### JLCPCBで全数実装を見積もる

組立図と3Dモデルでは、下段のPWR1を青、中段のPDB1を緑で描き分けています。発注時のレジスト色は両方とも緑を想定しています。

[ファイルを生成](../../guide.html#jlcpcb-export)し、`out/JLCPCB/r06/index.html` を開きます。配布用の `Tokoguma-r06-JLCPCB.zip` は展開してから使います。組合せは `PWR1-r05` と `PDB1-r06` です。**2種類を別々に見積もり、各フォルダのGerber ZIP、BOM、CPLを指定**してください。機体1台に各1枚が必要です。製造数と実装数は別に設定するため、裸基板の受取を避けたい場合は全枚数実装か余剰分の扱いを確認します。

| 基板 | [実装条件](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) | Basic | Extended | 品番の照合待ち |
|---|---|---:|---:|---:|
| PWR1 | Standard、両面、4層、t2.0、外層2 oz・内層1 oz | 87 | 109 | 12 |
| PDB1 | Standard、表側のみ、2層、t1.6、両面2 oz | 24 | 81 | 5 |

点数は各1枚あたりです。JLCPCBの[Standard実装は2枚から](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)です。1枚の欄は数量の換算用です。基板の製造枚数と実装枚数をそれぞれ指定します。部品番号は在庫や受注を保証しません。[実装前の部品確認](../../guide.html#pcb-sourcing)を参照してください。

1. [見積画面](https://cart.jlcpcb.com/quote)で外形、板厚、層数、銅厚を確認します。緑レジスト、白印字、ENIG、ビア両面テント、鉛フリー実装を想定。Standardの工程用レール、認識マーク、治具穴は製品外に工場側で追加し、[出荷前にレールを除去](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)する条件を確認してください。PDB1のØ13の開口は内周加工2か所です。
2. **空欄の部品も実装します。** `sourcing.csv` の `Check` はPWR1のC11～14、D1、D2、F7、K1～3、RS1・RS2と、PDB1のU1、C106・206・306・406です。メーカーと型番を照合し、見つからない場合は[部品登録を申請](https://jlcpcb.com/help/article/what-is-jlcpcb-parts-pre-order-service)します。RS1は2.5 mΩ、RS2は4 mΩで、同じ外形です。取り違えに注意してください。D1はVishay XFD11K45CA-M3/I（DO-218AC）。放熱面の分割開口と向きを確認します。D2の末尾 `-L`、PDB1のCx06（1200 µF、80 V）、U1の出力電圧とピン配置も照合します。
3. `sourcing.csv` の表裏別の個数と実装枚数を基に、実装ロスを含む必要数を確認します。背の高い電解とリレーは挿入実装の可否も確認してください。
4. 挿入部品の調達・実装を含め、PWR1が208点、PDB1が110点になることを確認します。未選択、在庫不足、無断代替があれば決済を保留してください。SMDは2D、挿入部品は3Dの実装プレビューで、回転、極性、タブ、1番端子を照合します。直付け線の穴は空けておき、ハーネス加工とU9への書き込みは別に行います。

[基板端から部品本体まで](https://jlcpcb.com/help/article/terms-and-conditions-of-jlcpcb-assembly-service)と、[噴流はんだ付け時のSMDと挿入部品の間隔](https://jlcpcb.com/blog/mixed-technology-pcb-assembly-combining-smt-and-tht)には、それぞれ2.5 mm以上を確保しています。PWR1は裏にもSMDがあります。工場の製造用データで裏面部品の保護方法と、直付け配線用の穴を塞がない処理を確認してください。入稿ガイド末尾の英文は製造備考の記入例です。

<a id="pcb-sourcing"></a>

### 実装前の部品確認

[入稿データ](../../guide.html#jlcpcb-export)の `index.html` には部品番号が未確定の9品種、計17点を掲載しています。数量はPWR1とPDB1を各1枚実装した場合です。`sourcing.csv` にある全品種のメーカー・型番・実装面を、[PWR1のBOM](../../electronics/PWR1/bom.csv)、[PDB1のBOM](../../electronics/PDB1/bom.csv)、実装図と照合します。

1. **表面のD2** は[Littelfuse TPSMB64A-L](https://www.littelfuse.com/assetdocs/tvs-diode-tpsmb-l-datasheet?assetguid=6984ae93-366c-4ab6-8b8a-967c2d463e54#page=2)を1枚に1個使います。単方向、逆スタンドオフ54.4 V、クランプ上限75 V（7 A、10/1000 µs）、刻印64AAL。帯のあるカソードをパッド1（BLOCK）に合わせます。[TPSMB64A-VR（C1977002）](https://www.lcsc.com/product-detail/C1977002.html)はクランプ上限が103 V（5.9 A）で試験条件も異なるため、置換しません。
2. **裏面のU5** は[Microchip MCP6549-I/SL（C640923）](https://jlcpcb.com/partdetail/C640923)を1枚に1個使います。チューブ品のSOIC-14（幅3.9 mm、ピッチ1.27 mm）です。梱包形態が実装設備に対応することと、1番ピンの向きを確認します。
3. **RS1とRS2** は同じ外形で、抵抗値はそれぞれ2.5 mΩと4 mΩです。実装図の位置と照合してください。電解の極性、リレーの端子、重量部品の保持方法も確認します。
4. **PDB1のJ2** は[WAGO 2060-452/998-404](https://jlcpcb.com/partdetail/C2765055)を1個。表面実装で、各極に前後2ランドがあります。挿入口をH10側に合わせます。[U2を含む印刷と接合](../../guide.html#guide-pdb1)の工程を確認します。
5. **部品番号と確保数を分けて確認します。** J2と[R104・204・304・404](https://jlcpcb.com/partdetail/C865232)は105点の先行実装にも必要です。工場の在庫が不足する場合は、同じ型番の[端子台1個](https://www.digikey.jp/ja/products/detail/wago-corporation/2060-452-998-404/15540283)と[180 kΩ抵抗4個](https://www.digikey.com/en/products/detail/yageo/RT0805BRD07180KL/1075647)の別途調達を見積もります。両案ともこの5点を省略できません。

#### PDB1を1枚作る場合

`PDB1-order.html` で実装枚数を選ぶと、必要数を確認できます。**全110点を工場で実装する案を優先**します。[Standard実装](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)で2枚作る場合はU1が2個、電解が8個です。33品種のうち31品種105点にJLCPCBの部品番号があります。残りは次の2品種です。数量は実装分で、予備や包装単位は含みません。

| 部位 | 指定品・取扱先の例 | 1枚分 | 照合条件 |
|---|---|---:|---|
| U1 | [RECOM RP50-4812SAW/P](https://www.mouser.ie/en/ProductDetail/RECOM-Power/RP50-4812SAW-P?qs=bDnubaabCY%2FEi%2Fb3IO7lPA%3D%3D) | 1 | 18～75 Vから12 V、正論理、放熱器なし。`/N`や放熱器付に置換しない |
| C106・206・306・406 | [日本ケミコン EKYC800ELL122MM25S](https://www.digikey.ch/en/products/detail/chemi-con/EKYC800ELL122MM25S/26120637) | 4 | 80 V 1200 µF、KYC、Ø18 × 25、ピッチ7.5。リップル定格と圧力弁上の隙間を維持 |

1. 工場の[Global Sourcing](https://jlcpcb.com/help/article/how-to-use-jlcpcb-global-sourcing-parts-service)と[在庫部品の併用条件](https://jlcpcb.com/help/article/pcba-parts-sourcing-instruction)を確認し、2品種の承認、予備数、総額と納期を見積もります。[同じ型番を複数の供給元に分けられない条件](https://jlcpcb.com/features/global-sourcing-parts)があるため、実装ロスを含めた全数を調達できるか、型番ごとに照合します。海外販売ページの掲載は調達成立を意味しません。全数案は `PDB1/` のBOM・CPLを使います。
2. 手配ロットや工程が合わない場合は、[国内工場での調達・支給](https://daitokkyu-kiban.com/parts/)を含めて比較します。分業する場合は `PDB1-105/` のGerber・BOM・CPLでJ1と全SMDを先行実装し、`PDB1-completion.csv` の5点を別の実装先に依頼します。追加工程の受入れ、予備数と検査方法を先に確認します。105点の状態では通電しません。

指定品を支給する場合は、開封前に実装先へ受入条件、梱包、余分に必要な数量を確認します。D2を含む保護部品の入手と実装の可否は未確認です。指定品を確保できない場合は発注を保留し、保護部品を省略した基板には通電しないでください。

<a id="wire"></a>

## ハーネスの長さの見積もり

[電装図](wiring.pdf) ・ [材料取り](wire_stock.csv) ・ [端子ごとの結線](terminations.csv)

[製作ナビの配線一覧](https://neka-nat.github.io/tokoguma/index.html#panel=wiring)で記号、信号、型番、脚から検索できます。配線を選ぶと端子番号と3D経路が開きます。「機体に重ねる」で周囲の部品を確認してください。「配線CSV」は絞り込んだ分を導体ごとに出力します。「1台分の材料」では全件を出力し、線材の集計から完成USBケーブルと電池メーカーの加工分を除いています。

<a id="w13-hold"></a>
<a id="w13"></a>

**W13はPDB1 Rev 0.6のJ2からPD1へ送る12 V線です。Piに直結しません。** [電装図9枚目](wiring.pdf#page=9)と[デッキの組立](../../guide.html#pdb1-fit)を併用します。赤・黒のUL1007 20 AWGを各150±5 mmで仮切りします。既製の両端圧着線は不要です。線材の切出しと端末処理は必要です。

| 部品・購入先 | 1台分 | 接続と注意 |
|---|---|---|
| [UL1007 20 AWG より線](https://kyushudenki.easy-myshop.jp/c-item-detail?ic=ul1007-20) | 赤・黒各150 mm | 約0.52 mm²、被覆外径約1.9 mm。赤はJ2.1 → PD1＋、黒はJ2.2 → PD1− |
| [J2 WAGO 2060-452/998-404](https://www.wago.com/us/pcb-interconnect/smd-pcb-terminal-block/p/2060-452_998-404) | 基板実装1個 | 被覆を8 mmむき、ボタンを押して挿入。相手側の圧着端子・ハウジングなし |
| [PD1 Yahboom YB-MPP01-V1.0](https://category.yahboom.net/collections/accessory/products/power-board-pi5) | U字USB-C付1組 | 12 Vは青いKF301-2Pのねじ端子へ。付属XH線は使わない。USB-CはPiへの給電専用 |
| [タカチ JKG016N](https://www.takachi-el.co.jp/products/JKG) ・ [購入例](https://www.marutsu.co.jp/pc/i/139195/) | H9とH10の2か所 | [板厚1.4～1.7 mm向けの保護縁](https://www.takachi-el.co.jp/assets/attachments/images/jkg_catalog.pdf)。1本260 mmから現物に合わせて切り出す候補 |
| [90142-0040](https://www.digikey.jp/ja/products/detail/molex/0901420040/760765) ＋ 90119-0109 | 1個＋8極 | W17とW19用。1、3、5、14、16、17、18、25番だけを使用 |

PD1のねじ端子側は現品のむき長・締付条件に合わせます。両端ともはんだ上げをしません。H10を通す経路は端子の分岐込みで各93.6 mm、端末と曲げの予長45 mmを含めて約139 mmです。仮切り145 mmで残る約6 mmは、簡略経路に対する計算値です。[余長を上段に逃がす方法](../../guide.html#pdb1-fit)も参照してください。実物で引留め、保護縁、曲げ、ねじ頭との干渉と保持を確認します。Piの物理2・4・6・9番は空きです。[5 A連続の試験条件](../../guide.html#w13-supply)を満たすまで実機運転を保留します。

長さは導体1本あたりのmmです。W13の `stock_mm` は仮切り、W14は端子部を除く既製線の公称長です。可動区間はHAA −10～＋10°を1°ごとに調べた最長中心経路に端末・整備用の予長を加え、5 mm単位で切り上げた値です。経路は `out/main/bom/routes.csv`、端子と信号は `terminations.csv` を優先します。USBは完成ケーブルを1行で計上します。実物の線径・被覆、曲げと引留め、挿抜、脚の可動域、温度を確認してから切断します。

| 脚 | PWR1 → 中継 | 中継 → PDB1 | W1共通 | W1P / W1C | W2 / W3 | Jx03 → 抵抗 |
|---|---|---|---:|---:|---:|---|
| FL | J3 → XT1　245 | XT1 → J101　110 | 105 | 80 / 220 | 85 / 155 | RD1　255 |
| FR | J4 → XT2　195 | XT2 → J201　110 | 105 | 80 / 220 | 85 / 155 | RD2　255 |
| RR | J5 → XT3　210 | XT3 → J301　110 | 105 | 80 / 80 | 85 / 155 | RD3　255 |
| RL | J6 → XT4　310 | XT4 → J401　110 | 105 | 80 / 190 | 85 / 155 | RD4　255 |

電源はJx02からW1P、CANはハブからW1C、分岐点からHAAのA側までがW1です。W2はHAAのB側からHFEのB側、W3はHFEのA側からKFEのA側。給電線はRLが最長、CAN引出しはFRが最長です。XT1～4とモータの両側の発電・残留電圧に注意します。

**W1の分岐で導体は切りません。** 例えば左前脚は、電源が80＋105＝185 mmの16 AWGを2本、CANが220＋105＝325 mmの24 AWGを1対です。モーター側は4極を1個共用します。上表は区間ごとの値で、ナビと配線CSVの合計長には共通区間105 mmを含みます。

W10の機体側は170です。**電池側の `W10_pack` はメーカーで端末処理した完成品を使い、切断しません。** 85は端末用の仮予長を含む材料の見積もりです。[電池の取付寸法](../../guide.html#guide-battery)に示す出口とコネクタの中心位置に合わせ、引留めと曲げを含む仕上がりを納入図で確認します。

W11は510、W12は300、W13は各150、W14は150。W16は460＋上蓋140、W17は100、W18は7芯390＋NTC 50・RESET 105・START 140、W19は240です。W15とCAN3は使いません。

放熱板裏は24 AWGを1本ずつ使う区間で、TS_A～Fの順に115、65、100、100、65、85です。[電装図8枚目](wiring.pdf#page=8)で結線を照合します。

### 既製品から検討できる配線

| 配線 | 1台分の候補 | 採用前に確認すること |
|---|---|---|
| W14 USB | [ICONSHOP IC-TOP1 約150 mm](https://item.rakuten.co.jp/icon-shop/ic-top1/) × 1本 | USB 2.0 A → C両端L字、端子部を除く。経路約140.5 mm。向き・成形部は仮寸法のため、現品で余長とフレームの隙間、データ通信と逆給電を照合 |
| W12 制御電源 | [東方電材 SVH-21T-300WR 300 mm](https://jp.rs-online.com/web/p/crimped-wire/0170875) 5本入りから赤2本 | 参考長300 mm × 2本。22 AWGと両端のSVH-21T-P1.1を要照合。VHR-2Nを両端に各1個用意し、各線の両端に極性を表示。 |
| XT1～4の2極給電 | [ServoCity 3802-0102-0600 600 mm](https://www.servocity.com/xt30-extension-fh-mc-to-mh-fc-600mm-length/) × 4本を加工する案 | 16 AWG。各脚で1本を上下に分けて基板へ直付け。XT30U-F.G.YとXT30U-M.G.Yの両型番、電流と有効長を要照合。 |
| W1～3 モーター | [RS02本体の付属線](https://www.switch-science.com/products/11442)を先に確認 | 本体1台にXT30(2+2)ケーブル1本。長さ・両端・線径・極性・CAN終端は未確定。W1は電源とCANで始点が異なります。 |

既製品の公称長と、予長を含む線材の長さは基準が異なります。仮組みで採用できた分だけ線材と端子の購入数から差し引きます。

24 AWGは用途を分けます。操作・監視用5.420 m、放熱板周辺（J9の4～7番、NTC、TS）に[耐熱線候補](https://litetec.base.shop/items/14692943)2.190 m、CAN用に2芯の撚り対線2.090 mです。配線CSVの「材料集計用mm」はCANのHに1対分、Lに0を入れています。[Hub V03の販売資料](https://rcdrone.top/ja/products/robstride-usb-can-hub-module)では2.54 mm・3極です。相手コネクタの型番、極性、3極目の扱いと終端設定は現物で確認します。

[motorstep]: https://github.com/RobStride/Product_Information/blob/0291af58c431e41a5acc32768c5f3e6bb2cea0f1/Product%20Literature/CAN2.0/RS02/RS02-20261030.stp
[spec]: https://github.com/RobStride/Product_Information/blob/0291af58c431e41a5acc32768c5f3e6bb2cea0f1/灵足时代RS系列产品规格介绍%282026.12.08%29.pdf
