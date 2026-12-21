# 部品のそろえ方

[機体](../../README.md) ・ [3Dプリント](printing.md) ・ [組立手順](assembly.md) ・ [電源](power.md) ・ [電池の仕様照会](rfq.md)

最初は試験片と相手部品を用意し、寸法を確かめてから同じものを必要数そろえます。記載の型番は設計に使った候補です。購入時に現行図面、仕様、入手性を確認してください。電池と基板は仕様確認と見積もりの段階です。

## どの表を使うか

| 入手方法 | 1台分の一覧 | 見方 |
|---|---|---|
| 購入 | [購入表 68項目](purchases.csv) | `id` が部品の識別子、`qty` が個数または組数。複数部品をまとめた行は仕様欄も読む |
| 造形・切削・板加工 | [製作部品表 18種類](parts.csv) ・ [加工穴表](machining.csv) | `print` は9種類20個、`cut` は金属座などの切削品3種類16個と平板6種類11枚 |
| 基板製作・実装 | [PWR1のBOM](../../electronics/PWR1/bom.csv) ・ [PDB1のBOM](../../electronics/PDB1/bom.csv) | 購入表のPWR1とPDB1の内訳。実装済みで入手する場合は実装部品を重複して購入しない |
| 配線 | [線材表 52区間](wire_stock.csv) ・ [端子表 136行](terminations.csv) | 導体ごとの長さと両端の信号。USBは完成ケーブルで1行 |

予備、工具、試験用の支持台、治具、試験片は別枠です。購入表の `review` 欄に、代替部品を選ぶ際の確認点を記載しています。単位は特記のない限りmmです。

<a id="frame-parts"></a>

## 胴体から作る場合

[ミスミの20角材](https://jp.misumi-ec.com/vona2/detail/110302683830/)で5シリーズ、長さ236、両端タップ加工TPWを選び、型番と図面を照合します。ナットは同じ5シリーズの[先入れ短めタイプ](https://jp.misumi-ec.com/vona2/detail/110302246850/)です。先に2本とナット・中央ねじ2組で[試験片](frame.md#trial)を確認できます。この分は1台分の数量に含まれます。

| 購入表ID | 1台分 | 確認する箇所 |
|---|---|---|
| `hfs` | `HFS5-2020-236-TPW` ×4 | 20角、溝幅6、両端M5深さ15。長さ、直角度、実際に使えるねじ深さ |
| `slot5` | `HNTJ5-5` ×4 | [各角材に1個ずつ](frame_slots.csv)。両端をふさぐ前に挿入 |
| `end_fix` | ボタンM5×16と[旧JIS平座金](https://www.ikekin.co.jp/products/2291/) 5.5×12×0.8を各8 | 端面。頭径9.5、高さ2.75以内、座ぐりØ12.6深さ4 |
| `join_fix` | ボタンM5×12と平座金5.3×10×1を各4 | 中央。厚さ3の段2枚を重ねる |
| `deck_fix` | 六角穴付M3×25、M3インサートL5.7を各4 | デッキの側面。頭径5.5 |
| `hub_mount`、`pi_mount` | M3×6とM3インサートL5.7各4、M2.5×5とM2.5インサートL4各8 | デッキ上のHub、PiとIMU |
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

[CADの生成方法](../development.md)に従い、見積先に単品STEP、数量、材質、[加工穴表](machining.csv)を渡します。M01は8個、M02とM03は各4個です。M04は4枚、板金用のDXFも使えます。寸法公差や仕上げは相手部品を測って指定してください。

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
- `spreader` はアルミt4を1枚、`screen_side` と `screen_end` は耐熱絶縁板t1.6を各2枚、`guard` は耐熱絶縁板t2を1枚使います。[放熱板と上面の穴](fit.pdf#page=4)、爪と溝、角の仕上げ、熱の影響を照合します。熱源の周りはPETGで代用しないでください。

## 専用基板と電池を見積もる

[![下段PWR1。手前が機体右。リレー3個、分岐用の電解コンデンサ4個と上段への配線](img/pwr1_plan.png)](../../electronics/PWR1/README.md)

機体には各基板を1枚使います。実装を委託する場合は、基板ごとに回路図、KiCadプロジェクト、BOMをそろえ、必要数と実装面を指定します。**見積もりと製造承認は分けてください。** [基板データの出力手順](../development.md#pcb)で生成するファイルには、単独では実装に使えないものがあります。

| 取付位置 | 基板と実装範囲 | 受入と分担 |
|---|---|---|
| 下段 | [PWR1 Rev 0.5](../../electronics/PWR1/README.md) 4層、表面実装190点、挿入18点、別に直付け線6組 | [原寸3枚目](fit.pdf#page=3)。K1～3、RS1・RS2、F1～7、補助電源、逆流抑制、予備充電、監視と書込み用ヘッダ。リレー端子・ヒューズ・引留め・裏面の突き出し・重量のある部品の振動対策を確認 |
| 中段 | [PDB1 Rev 0.4](../../electronics/PDB1/README.md) 2層、表面実装93点、挿入7点、別に直付け線12組 | [原寸1・2枚目](fit.pdf)。脚別放電と5 V。C106～406の極性、THN単出力版の向き、JSTの1番、D²PAKの実装を照合。部分実装なら `PDB1-population.csv` の `M1_only` が左前24点、`5V_only` が制御4点 |

- 電池は `DNK-LTB10S1PC21P45B` の **20 A・110×30×143 mm** 仕様が第一候補です。[技術照会票](rfq.md)に沿ってBMS、主ヒューズFMAIN、出力停止、W10の電池側ハーネス、指定充電器を含めて照会します。設計時点でメーカーの適合回答はありません。
- PWR1の[起動時の確認回路](../../electronics/PWR1/README.md#k2-check)はRev 0.5の監視コードと組にします。R98～105は各30 Ωです。[モーター側に放電回路を追加する案](simulation.md#sim-local)は今回の購入品に含みません。
- 予備充電用W11は [LPS0300H4R70JB](https://www.vishay.com/docs/50052/lps300.pdf) 4.7 Ωを1個、各脚の回生用RD1～4は [LPS0300H2R00FB](https://www.digikey.jp/ja/products/detail/vishay-sfernice/LPS0300H2R00FB/10719698) 2 Ωを4個。外形が同じなので抵抗値で識別します。M4丸端子はW11用16 AWGが2個、RD用14 AWGが8個です。端子ねじ・ブーツと固定ねじ・接触材の付属範囲を確認します。
- 放熱板の表に103JT-025を1個、裏に常閉の [67L060](https://www.digikey.com/en/products/detail/sensata-airpax/67L060/1631971) を5個使います。**温度上昇で開く型**を指定し、絶縁性の熱伝導接着材とリード用の絶縁スリーブを用意します。
- 圧着相手はPDB1側のW12・W13だけを[PDB1部品表](../../electronics/PDB1/bom.csv)に記載。PWR1側のW12、W16・W18・W19、Piの共用ハウジングと端子は[本体購入表](purchases.csv)に含めます。J9はXHP-7。J10の3・4番は空けます。SM3の共通線はハウジングから25 mm離して絶縁分岐します。

見積先には両面の表面実装、挿入部品、直付け線、支給品、書き込み、検査をどこまで含めるか伝えてください。代替部品には型式、外形、定格と変更箇所の提示を求め、コネクタの相手側とケーブル加工を別項目にすると照合しやすくなります。

<a id="jlcpcb"></a>

### JLCPCBで全数実装を見積もる

組立図と3Dモデルでは、下段のPWR1を青、中段のPDB1を緑で描き分けています。発注時のレジスト色は両方とも緑を想定しています。

[ファイルを生成](../development.md#jlcpcb-export)し、`out/JLCPCB/r05/index.html` を開きます。配布用の `Tokoguma-r05-JLCPCB.zip` は展開してから使います。組合せは `PWR1-r05` と `PDB1-r04` です。**2種類を別々に見積もり、各フォルダのGerber ZIP、BOM、CPLを指定**してください。機体1台に各1枚が必要です。製造数と実装数は別に設定するため、裸基板の受取を避けたい場合は全枚数実装か余剰分の扱いを確認します。

| 基板 | [実装条件](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) | Basic | Extended | 品番の照合待ち |
|---|---|---:|---:|---:|
| PWR1 | Standard、両面、4層、t2.0、外層2 oz・内層1 oz | 87 | 109 | 12 |
| PDB1 | 表側のみ、2層、t1.6、両面2 oz。仕様が合えばEconomicも比較 | 24 | 71 | 5 |

点数は各1枚あたりです。[JLCPCBの公表条件](https://jlcpcb.com/blog/reduce-pcb-assembly-cost-prototype)では通常、製造は各5枚から、実装は各2枚からです。全枚数を実装する場合は各5枚分の見積額になります。BasicとExtendedは部品の区分で、StandardとEconomicは実装サービスの区分です。StandardではBasicも部品供給機の段取り費の対象です。部品番号は在庫や受注を保証しません。先に[部品ごとの調達状況](#pcb-sourcing)を確認してください。

1. [見積画面](https://cart.jlcpcb.com/quote)で外形、板厚、層数、銅厚を確認します。緑レジスト、白印字、ENIG、ビア両面テント、鉛フリー実装を想定。Standardの工程用レール、認識マーク、治具穴は製品外に工場側で追加し、[出荷前にレールを除去](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)する条件を確認してください。PDB1のØ13の開口は内周加工2か所です。
2. **空欄の部品も実装します。** `sourcing.csv` の `Check` はPWR1のC11～14、D1、D2、F7、K1～3、RS1・RS2と、PDB1のU1、C106・206・306・406です。メーカーと型番を照合し、見つからない場合は[部品登録を申請](https://jlcpcb.com/help/article/what-is-jlcpcb-parts-pre-order-service)します。RS1は2.5 mΩ、RS2は4 mΩで、同じ外形です。取り違えに注意してください。D1はVishay XFD11K45CA-M3/I（DO-218AC）。放熱面の分割開口と向きを確認します。D2の末尾 `-L`、PDB1のCx06（1200 µF、80 V）、U1の出力電圧とピン配置も照合します。
3. 既掲載の不足品は事前購入の可否を確認します。[Global Sourcing](https://jlcpcb.com/features/global-sourcing-parts)を使う場合、部品は別決済で、JLCPCBの倉庫に入荷してから実装注文に使えます。ガイドにある1・2・5枚分の数量は基板に載る個数です。`sourcing.csv` の表裏別の個数と実装枚数を基に、最低購入数、実装ロス分、背の高い電解とリレーの挿入実装への対応を購入前に確認します。
4. 挿入部品の調達・実装を含め、PWR1が208点、PDB1が100点になることを確認します。未選択、在庫不足、無断代替があれば決済を保留してください。SMDは2D、挿入部品は3Dの実装プレビューで、回転、極性、タブ、1番端子を照合します。直付け線の穴は空けておき、ハーネス加工とU9への書き込みは別に行います。

[基板端から部品本体まで](https://jlcpcb.com/help/article/terms-and-conditions-of-jlcpcb-assembly-service)と、[噴流はんだ付け時のSMDと挿入部品の間隔](https://jlcpcb.com/blog/mixed-technology-pcb-assembly-combining-smt-and-tht)には、それぞれ2.5 mm以上を確保しています。PWR1は裏にもSMDがあります。工場の製造用データで裏面部品の保護方法と、直付け配線用の穴を塞がない処理を確認してください。入稿ガイド末尾の英文は製造備考の記入例です。

<a id="pcb-sourcing"></a>

### 試作基板の部品調達

[入稿データを生成](../development.md#jlcpcb-export)し、`out/JLCPCB/r05/procurement/index.html` で実装する基板を選びます。**PWR1はD2の入手経路を先に確認し、U5はチューブ品で取り寄せます。** D2の小口供給と実装先の受入は未確認です。販売品番の照合だけでは部品を確保できません。

| 実装枚数 | 全実装点 | 個別照会 | うち2社で販売品番を照合 | 国内代理店に照会 |
|---|---:|---:|---:|---|
| PDB1のみ2枚 | 200点 | 3品種18点 | 3品種18点 | なし |
| PWR1のみ2枚 | 416点 | 14品種62点 | 13品種60点 | D2 2個 |
| 両方を各2枚 | 616点 | 16品種80点 | 15品種78点 | D2 2個 |

2026年12月20日取得の[JLCPCB公開在庫](../../electronics/jlcpcb-stock.csv)と[販売品番](../../electronics/supplier-parts.csv)に基づく見積例です。両基板共通の10 kΩ抵抗 `CRCW201010K0FKEFHP` はPWR1に10個、PDB1に8個で計18個。個別照会の内訳は番号未確定9品種34点、掲載在庫ゼロ6品種30点、数量不足1品種16点です。実装ロスは含みません。

- **PDB1だけを先行する場合**は `procurement/PDB1/` を使います。照会対象は上記の抵抗8個、電解 `EKYC800ELL122MM25S` 8個と5 V出力の `THN 30-4811WI` 2個です。
- **PWR1 R98～105** は[352230RFT](https://jlcpcb.com/partdetail/C4244345)の掲載数が3個で、必要な16個に対して13個不足です。[同一の実装注文で同じ品番の調達元を混ぜる制限](https://jlcpcb.com/features/global-sourcing-parts)があるため、Global Sourcingでは16個全数とロス分を照会します。[F1～4](https://jlcpcb.com/partdetail/C3162994)も2枚で8個、5枚なら20個必要です。掲載数10個では5枚分を賄えません。

#### PWR1だけを2枚実装する場合

| 手配の順序 | 実装位置 | 2枚分 | 手配方法 |
|---|---|---:|---|
| 1　供給と実装可否の確認 | D2 | 2個 | 指定品の直接手配を検索。扱いがなければ国内調達と支給審査に進む |
| 2　型番で取り寄せ | U5 | 2個 | チューブ品で実装できるか確認し、Global Sourcingで全数を見積もる |
| 3　番号未確定の6品種 | D1、F7、RS1、RS2、C11～14、K1～3 | 22個 | メーカー型番で検索し、見つからなければ登録を依頼。電解とリレーは挿入実装の可否も確認 |
| 4　掲載在庫ゼロの他の5品種 | RT1、U1、U3、R11～14・84、R83・90 | 20個 | 部品番号で事前購入を確認。納期が合わなければGlobal Sourcingで全数を見積もる |
| 5　数量不足の1品種 | R98～105 | 16個 | Global Sourcingで全数を見積もる |

各品番の実装数に[見積画面の実装ロス](https://jlcpcb.com/features/global-sourcing-parts)を加え、最低購入数と販売単位に合わせます。**D2の見通しが立つまで他の品番も購入を保留します。** 取り寄せた部品は原則としてJLCPCBでの実装に使うため、国内実装に切り替える場合は購入前に判断してください。

#### D2とU5の指定

1. **表面のD2** は[Littelfuse TPSMB64A-L](https://www.littelfuse.com/assetdocs/tvs-diode-tpsmb-l-datasheet?assetguid=6984ae93-366c-4ab6-8b8a-967c2d463e54#page=2)を1枚に1個使います。単方向、逆スタンドオフ54.4 V、クランプ上限75 V（7 A、10/1000 µs）、刻印64AAL。帯のあるカソードをパッド1（BLOCK）に合わせます。[TPSMB64A-VR（C1977002）](https://www.lcsc.com/product-detail/C1977002.html)はクランプ上限が103 V（5.9 A）で試験条件も異なるため、置換しません。
   - [ジェイレップ](https://www.j-rep.com/products/littelfuse/)にカットテープでの有償小口販売、最低数、納期、単価を示す書類と海外実装への支給可否を照会します。[幅12 mmのテープで1リール3000個](https://www.littelfuse.com/assetdocs/tvs-diode-tpsmb-l-datasheet?assetguid=6984ae93-366c-4ab6-8b8a-967c2d463e54#page=5)は標準梱包です。必要購入数は実装先の予備分と販売単位で決めます。[単体重量0.093 g](https://www.littelfuse.com/assetdocs/tvs-diode-tpsmb-l-datasheet?assetguid=6984ae93-366c-4ab6-8b8a-967c2d463e54#page=4)はメーカー参考値です。支給時の申告は購入ロットの書類と照合します。
   - 小口販売が難しい場合は[コアスタッフ](https://www.zaikostore.com/zaikostore/mitesuguCoreStaff)で[メーカーまたは正規代理店仕入れの品](https://www.zaikostore.com/zaikostore/service/guide)に限定して見積もります。同社の小口販売は公開されていますが、指定型番の在庫と販売単位は未確認です。
   - 並行してJLCPCBに同型番の直接調達可否を確認します。直接調達できる場合は支給を取りやめます。支給の場合は[新規登録と実装審査](https://jlcpcb.com/help/article/important-note-before-you-consign-the-part-to-jlcpcb)で品番・梱包・必要数を確認します。[メーカーサンプル](https://www.littelfuse.com/products/overvoltage-protection/tvs-diodes/automotive-diodes/automotive-tvs-diodes/tpsmb-l/tpsmb64a-l)は委託利用と価格証明を両社が受け入れる場合に限ります。
2. **裏面のU5** は[Microchip MCP6549-I/SL](https://www.digikey.com/en/products/detail/microchip-technology/MCP6549-I-SL/458369)を1枚に1個使います。試作用BOMは[チューブ品 C640923](https://jlcpcb.com/partdetail/C640923)です。[メーカーの品番体系](https://ww1.microchip.com/downloads/aemDocuments/documents/MSLD/ProductDocuments/DataSheets/MCP6546-Open-Drain-Output-Sub-Microamp-Comparators-DS20001714.pdf#page=39)でリールを表す `T` を外し、温度区分 I（−40～85 °C）とSL（14ピンSOIC、幅3.9 mm、ピッチ1.27 mm）は維持しました。旧BOMのC626822との混用を避けます。
   - C640923の掲載在庫は0個です。[Global Sourcing](https://jlcpcb.com/features/global-sourcing-parts)でメーカー型番を検索し、全数と予備分をまとめて見積もります。比較用の販売品番はDigiKey `MCP6549-I/SL-ND` と[Mouser](https://www.mouser.fr/en/c/semiconductors/amplifier-ics/analog-comparators/?m=Microchip&series=MCP6549) `579-MCP6549-I/SL`。小分け梱包、再テープ化、手実装の費用と実装注文で選ぶ品番を確認します。取り寄せ不可の場合のみ、同じ型番を購入して支給できるか確認します。

**日本からJLCPCBに支給する場合**は[海外支給手順](https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb)に従います。実際の発送元に合わせて中国本土外を選ぶと、市場価格で部品を売却して買い戻す扱いになります。価格証明、原産国、単体重量などを用意します。ICのU5を支給するときはウェハ拡散国も必要です。2026年12月11日版の取扱手数料は申告額の2%で、最低1発送10米ドル、返金対象外です。送料と関税・輸入増値税の預り金は別です。契約と費用を確認し、承認後の `Awaiting shipment` になるまで発送しません。送付先は申請画面に表示される香港倉庫です。

**発注の判断**は、品番・実装面・向きが一致し、倉庫で実装ロス込みの必要数が使え、見積もりに全208点が含まれた段階で行います。D2を入手できても海外支給が難しい場合は、[部品支給と実装・検査に対応するHSET](https://240search.net/works01/)に国内工場を指定してPWR1一式の見積もりを依頼する方法があります。D2の供給元が決まらない場合はPWR1の発注を保留します。保護部品を省いた基板は使いません。

#### 見積用のファイル

- `D2-ja.txt` はジェイレップ宛ての照会文です。`pwr1-en.txt` はJLCPCB宛てで、D2の支給と、在庫が不足する場合のU5の取寄せだけを扱います。`jlcpcb-en.txt` は個別照会品全体を含むので、同じ依頼を重ねないでください。
- `rfq.csv` は面別の実装数、`new-parts.csv` は番号未確定品の形状・梱包候補・メーカー資料、`review.csv` は販売店2社の比較対象外の部品、`plan.csv` は在庫の取得時刻と実装位置を含む全品種です。`Next step` 列で品番ごとの手配方法を確認できます。
- `digikey.csv` と `mouser.csv` は価格比較用です。[DigiKey myLists](https://www.digikey.jp/ja/mylists)と[Mouserの価格・在庫状況アシスタント](https://www.mouser.jp/ja/price-availability-assistant/)に読み込む際は、販売品番と数量を指定します。実装先への手配、合算と単独のリスト、販売店2社への注文を重複させないでください。

実装ロス、最低購入数、納期、部品の輸入・検査費、リレーや電解の取付費を見積もりで確認します。基板の入稿には[各基板のGerber ZIP、BOM、CPL](#jlcpcb)を使います。

<a id="wire"></a>

## ハーネスの長さの見積もり

[電装図](wiring.pdf) ・ [材料取り](wire_stock.csv) ・ [端子ごとの結線](terminations.csv)

長さは導体1本あたりのmmです。`stock_mm` はHAA −10～＋10°を1°ごとに調べた最長中心経路に端末・整備用の予長を加え、5 mm単位で切り上げた値です。経路は `out/main/bom/routes.csv`、端子と信号は `terminations.csv` を優先します。USBは完成ケーブルを1行で計上します。実物の線径・被覆、曲げと引留め、挿抜、脚の可動域、温度を確認してから切断します。

| 脚 | PWR1 → 中継 | 中継 → PDB1 | W1共通 | W1P / W1C | W2 / W3 | Jx03 → 抵抗 |
|---|---|---|---:|---:|---:|---|
| FL | J3 → XT1　245 | XT1 → J101　110 | 105 | 80 / 210 | 85 / 155 | RD1　255 |
| FR | J4 → XT2　195 | XT2 → J201　110 | 105 | 80 / 220 | 85 / 155 | RD2　255 |
| RR | J5 → XT3　210 | XT3 → J301　110 | 105 | 80 / 80 | 85 / 155 | RD3　255 |
| RL | J6 → XT4　310 | XT4 → J401　110 | 105 | 80 / 190 | 85 / 155 | RD4　255 |

電源はJx02からW1P、CANはハブからW1C、分岐点からHAAのA側までがW1です。W2はHAAのB側からHFEのB側、W3はHFEのA側からKFEのA側。給電線はRLが最長、CAN引出しはFRが最長です。XT1～4とモータの両側の発電・残留電圧に注意します。

W10の機体側は170です。**電池側の `W10_pack` はメーカーで端末処理した完成品を使い、切断しません。** 85は端末用の仮予長を含む材料の見積もりです。[照会図の2枚目](battery-rfq.pdf#page=2)に示す出口とコネクタの中心位置に合わせ、引留めと曲げを含む仕上がりを納入図で確認します。

W11は510、W12は285、W13は135、W14は180。W16は460＋上蓋140、W17は80、W18は7芯390＋NTC 50・RESET 105・START 140、W19は230です。W15とCAN3は使いません。

放熱板裏は24 AWGを1本ずつ使う区間で、TS_A～Fの順に115、65、100、100、65、85です。[電装図8枚目](wiring.pdf#page=8)で結線を照合します。

[motorstep]: https://github.com/RobStride/Product_Information/blob/0291af58c431e41a5acc32768c5f3e6bb2cea0f1/Product%20Literature/CAN2.0/RS02/RS02-20261030.stp
[spec]: https://github.com/RobStride/Product_Information/blob/0291af58c431e41a5acc32768c5f3e6bb2cea0f1/灵足时代RS系列产品规格介绍%282026.12.08%29.pdf
