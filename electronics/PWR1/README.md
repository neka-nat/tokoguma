# PWR1 Rev 0.3　10S主電源・駆動遮断・停止監視

[機体](../../README.md) ・ [回路図](PWR1.pdf) ・ [KiCad 9](PWR1.kicad_pro) ・ [部品表](bom.csv) ・ [電装と結線](../../docs/main/wiring.pdf#page=2) ・ [原寸照合図](../../docs/main/fit.pdf#page=3) ・ [検査票E](../../docs/main/inspection.pdf#page=3)

**未製作・未通電の試作設計です。** [中段のPDB1](../PDB1/README.md)と合わせて1機に各1枚。PWR1は10S入力を制御、監視、駆動の3系統に分け、停止要求時は駆動の励磁を外します。機械保持や停止距離は保証されません。保守時は機体を別に支持し、全電源を隔離して負荷側の発電と残電圧を確認します。

[![機体上面から見たPWR1。右が前。右上が電池入力、下端の4組が脚への給電、中央にK3・K2・K1](../../docs/main/img/pwr1_plan.png)](../../docs/main/shell.html#pwr1)

## 全数実装の指定

[JLCPCBの指定方法](../../docs/main/parts.md#jlcpcb)と[入稿ファイルの生成](../../docs/development.md#jlcpcb-export)を参照してください。表24点、裏118点、挿入18点です。J1～6はハーネスを直付けする穴です。

- 制御電源用のJ7とF5を内側に寄せました。W12はJ7の1番と2番を確認し、[原寸図](../../docs/main/fit.pdf#page=3)で外形と穴位置を照合します。
- 裏面のF7、Q6、Q10と周辺部品を移動し、挿入部品のリードをはんだ付けする空間を確保しました。最も近いのはR79とC13のランドで、設計上の間隔は約2.55 mmです。リレーの重複端子を含む全極と、裏面部品に対するはんだブリッジの有無を検査します。
- 0805の100 nFは[100 V品](https://jlcpcb.com/partdetail/C28233)に統一しています。MLCCの実効容量は使用電圧・温度で確認します。R58・59・78・79は[2010、2.2 kΩ、1 W](https://jlcpcb.com/partdetail/C51048234)、R76は[2512、1.5 kΩ、3 W](https://www.te.com/en/product-5-2176231-3.html)です。基板上での許容損失とパルス耐量は別に評価します。
- 調達確認が必要なC11～14、D1・2、F7、K1～3、RS1は全て実装します。保護素子はメーカー、末尾記号、パッケージを照合し、リレーと電解は端子のはんだ付け、重量物の保持と高さを確認してください。

## 取付と基板仕様

- 174 × 112 mm、角C3、FR-4 t2.0、4層。銅厚は部品面から70 / 35 / 35 / 70 µmを想定。In1はGND。主回路の幹に5.4 mm幅の区間を設けています。J1や半導体の端子付近には狭い区間があります。最小線幅・信号の間隔は0.20 mm、Powerクラスの間隔は0.45 mm。電流・温度・絶縁の適合は別に審査します。
- KiCadの表面から180°回転した向きで機体に装着します。機体座標は `X = 150 − Xpcb`、`Y = Ypcb − 100`。下面Z=−40、部品面Z=−38。ボディの[床にある6か所](../../docs/main/fit.pdf#page=13)に絶縁M3支柱L6を立てます。対称位置の予備穴は空けます。[組立手順](../../docs/main/assembly.md)と[搭載図](../../docs/main/img/lower_plan.png)で前後を確認します。
- 搭載質量は基板83 g、リレー3個で360 g、電解4個で58 g、ほか66 gを仮置きし、合計567 g。重量部品の衝撃による抜け・はんだ疲労、固定方法、圧力弁側の空間、底面の突出と絶縁を照合します。簡略形状は干渉検査用です。
- 172参照のうち実装160点はSMD 142点と挿入18点。J1～6は直付け線、H1～6は非めっき穴。両面実装後に挿入、検査、線材の取付と引留めが必要です。実装座標はフットプリント原点です。大型端子のはんだ充填、吸着中心、回転角、ペースト、銅厚と穴径の製造公差を実装先と確認します。

[![裏面を下から見る。上側が機体右。左上の予備充電補助回路、中央の監視ICと論理回路](../../docs/main/img/pwr1_bottom.png)](PWR1.pdf)

## 接続と保護の分担

| 部位 | 実装と接続 | 残る確認 |
|---|---|---|
| 電池側 | [保護付きパックの照会条件](../../docs/main/rfq.md)。BMS、FMAIN 20 A候補（0463020.ER）、出力停止をパック内に含める | [463シリーズ](https://www.littelfuse.com/assetdocs/littelfuse_fuse_463_datasheet?assetguid=88712508-4e84-47b4-8b7a-48de59683a3a)等のDC遮断容量、推定短絡電流、ケーブル、BMSと枝の時間電流特性を供給元と照合 |
| J1とVB | W10、1＝PACK＋、2＝GND。[U1](https://www.ti.com/lit/ds/symlink/lm74700d-q1.pdf)＋[Q1](https://www.infineon.com/part/IPB048N15N5LF)（150 V）で逆接・逆流を抑制。RS1 2.5 mΩ、[U2](https://www.ti.com/lit/ds/symlink/ina240.pdf) 50倍、125 mV/Aで補機込みの放電電流を監視 | 逆流量は別の双方向計で測定。Q1の両端とU1の検出端子を別々に測る。D1・D2とD8の限界は下記を参照。TVSに回生を負担させない |
| 制御・監視 | VB → F5 3.15 A候補 → J7・W12でPDB1へ。VB → F6 1 A → [U3](https://www.tracopower.com/products/tel10wi.pdf)でAUX12、[U4](https://www.ti.com/lit/ds/symlink/lm78m.pdf)でU9用5 V。U3の一次・二次の戻りは共通 | F5・F6の突入と保護協調、K1～3の同時動作、U4発熱と電源降下。12 Vを失っても脚側の発電に備える |
| 主接点 | VB → K1 → MID → K2 → BUS。MID → K3 → PRE → J2.1 → W11 → J2.2 → BUS。各リレーは1 → 2、3 → 4の接点を直列化し、2と3を銅箔で接続。5は駆動FET、6は停止接点経由の12 V | [HE-Vの底面図と使用上の注意](https://industry.panasonic.com/ac/cdn/e/control/relay/interception/catalog/mech_eng_hev.pdf#page=5)。1・3が順方向の電源側。各接点端子2穴、コイル各1穴。逆向きの開閉、遮断失敗、相互加熱、絶縁を評価 |
| 予備充電 | K3が有効な間、直列の[Q6とQ10](https://www.infineon.com/assets/row/public/documents/24/49/infineon-irf5210s-datasheet-en.pdf#page=2)、F7 2 Aと[1.5 Ω ×4並列](https://www.vishay.com/docs/20043/crcwhpe3.pdf)でW11の最終段を補助。Q7・Q11が各ゲートを引き下げ、D7・D9が各VGSを制限。[U11](https://www.ti.com/lit/ds/symlink/tlv1701.pdf)はPRE−BUSが公称1.2 × VCCを超えると補助を禁止 | ADCとは別の差電圧判定。開放・短絡、両MOSFETの過渡動作領域、F7のI²t、抵抗のパルス耐量、実負荷の突入を要確認 |
| J3～6 | 各[F1～4 5 A](https://www.littelfuse.com/~/media/electronics/datasheets/fuses/littelfuse_fuse_885_datasheet.pdf.pdf)の負荷側にC11～14と10 kΩを各1本。1＝脚＋、2＝GND。順にXT1～4を介してFL、FR、RR、RL | XTを切るとPWR1側に1500 µFと10 kΩ、PDB1側に1000 µFと10 kΩが残る。1脚ずつ両側の電圧を確認。電解コンデンサと中継を含む配線の許容電流・リップル・温度を確認 |

[電源経路と回生の計算](../../docs/main/power.md)には機体へ搭載する際の条件と注意点を記載しています。

### 入力保護の限界

- PACKに[双方向D1](https://www.littelfuse.com/assetdocs/littelfuse_tvs_diode_5_0smdj_datasheet.pdf?assetguid=2b2f4a8c-2e81-4894-8d41-3d748bb79e68#page=2)、BLOCKに[単方向D2](https://www.littelfuse.com/assetdocs/tvs-diode-tpsmb-l-datasheet?assetguid=6984ae93-366c-4ab6-8b8a-967c2d463e54#page=2)を置きます。個別の10/1000 µs試験のクランプ値はそれぞれ69.4 V（72.1 A）、75 V（7 A）。実機のピークは線束、電流、温度で変わります。
- [TIの回路例（図5）](https://www.ti.com/lit/an/slyt872/slyt872.pdf#page=3)を参考に、U1のCATHODE端子（KS）をR76（1.5 kΩ）経由でBLOCKに接続し、[D8](https://www.onsemi.com/pdf/datasheet/1smb5913bt3-d.pdf#page=3)のカソードをKS、アノードをPACKに接続します。PACKが−42 V、BLOCKに＋42 Vが残る場合、Q1には84 Vかかります。D8を理想的な62 Vと仮定するとKSは＋20 V、電流14.7 mA、D8に0.91 W、R76に0.32 W。D8の58.9～65.1 Vは6 mAでの値です。実電流での電圧と過渡発熱を確認し、D8開放時にはU1にも84 Vがかかることを考慮します。
- [U1のCATHODE電流](https://www.ti.com/lit/ds/symlink/lm74700d-q1.pdf#page=6)を3.5 µAと置くと、R76によってKSはBLOCKより5.25 mV低くなります。逆流検出の遅れと逆電流は、D8の漏れ・容量、配線容量と温度を含めて評価します。
- [U1の絶対最大定格](https://www.ti.com/lit/ds/symlink/lm74700d-q1.pdf#page=4)はANODE対GNDが−65～70 V、CATHODE対ANODEが−5～75 Vです。D1の負側試験点に相当する−69.4 Vでは前者を超えます。PACKが42 V、BLOCKが75 VならKSも約75 Vとなり、推奨動作上限65 Vを超えます。**極性を機械的に制限し、出力停止と残電圧の確認が必要です。サージ対策が確定するまで電池接続は保留です。**
- [F1～7の885シリーズ](https://www.littelfuse.com/assetdocs/littelfuse-fuse-885-datasheet?assetguid=f4426cf6-2a53-41b3-b8da-211f7a44fad1)は電線、銅箔、端子の許容値、温度低減、BMSとの選択遮断、突入と反復パルスで選定します。[THNの推奨](https://www.tracopower.com/products/thn30wi.pdf#page=2)は3 A遅延形です。F5候補の3.15 A品との同等性は未確認です。[454シリーズ](https://www.littelfuse.com/assetdocs/fuse-452-and-454-datasheet?assetguid=8c87aa93-80a7-4ea8-8749-a19ba03901c2)の3 A遅延形は、ランド寸法と遮断能力が異なるためそのまま置換できません。FMAINも16 A連続で定格の80%となるため、パック内の温度で再評価します。
- K1～3はAHEV2291を各2極直列で使います。抵抗負荷25 Aと逆向きの遮断条件を区別します。逆方向の20 A、400 V DC、L/Rが1 ms以下という資料の条件、容量性負荷の突入上限、開放時の逆起電力を実負荷に照らして評価します。

### 直流での遮断能力

下表は[主ヒューズ候補の463](https://www.littelfuse.com/assetdocs/littelfuse_fuse_463_datasheet?assetguid=88712508-4e84-47b4-8b7a-48de59683a3a#page=1)と[基板上の885](https://www.littelfuse.com/assetdocs/littelfuse-fuse-885-datasheet?assetguid=f4426cf6-2a53-41b3-b8da-211f7a44fad1#page=1)の資料に記載された、直流での試験条件の一例です。機体の短絡電流は未確定です。

| 場所 | 定格 | 遮断電流と試験電圧 | 公称溶断I²t（A²s） |
|---|---:|---:|---:|
| パック内 FMAIN | 20 A | 1400 A、48 V DC | 433 |
| F1～4 | 5 A | 1500 A、125 V DC | 35 |
| F5 | 3.15 A | 1500 A、125 V DC | 13.35 |
| F6 | 1 A | 1500 A、350 V DC | 0.80 |
| F7 | 2 A | 1500 A、350 V DC | 4.70 |

電池メーカーに最小内部抵抗、推定最大短絡電流とBMSの応答を照会し、配線やコンデンサも含めて各位置で評価します。公称溶断I²tにはアーク期間が含まれません。溶断特性のばらつき、全遮断時間、電線・銅箔の耐量と部品の認証条件を確認します。

### 予備充電の故障時

補助経路は PRE → Q6 → Q10 → F7 → R53～56 → BUS です。Q6・Q10は同じ向きで、どちらか1個が短絡しても、他方がオフなら順方向の補助電流を阻止できます。両方のドライバはEN2を共有します。共通の誤指令、両素子短絡、ボディダイオードを通る逆方向の電流を考慮します。

42 V、未充電の20 mF、共通経路0～0.2 Ωの計算例では、K3の投入直後に単独短絡で約9 A、両素子短絡で約73～112 A、誤って両方を先にオンにすると約66～97 Aです。後の2例はHE-Vの容量性負荷の突入条件を外れます。F7の溶断前に接点や半導体が損傷する可能性があります。計算条件は [補助回路のモデル](../../src/tokoguma/onboard/protection.py) を参照してください。

## パネルとPi

[線ごとの端子表](../../docs/main/terminations.csv)と[機体側の購入表](../../docs/main/purchases.csv)に相手側の部品を記載しています。線番とハウジングの穴番号を区別します。特にJ10では端子間に空きがあります。

| 端子 | ピン番号順 | 用途 |
|---|---|---|
| J7・W12 | 1 FCTRL、2 GND | PDB1へ制御用電源 |
| J8・W16 | 1 AUX12、2 NC_A、3 AUX12、4 NC_B | SM4を経由。保持形STOPのNC接点AがK1、BがK2・K3のコイル正側を直接切る |
| J9・W18 | 1 GND、2 ARM_N、3 START_N、4 HOT、5 GND、6 TH_LOOP、7 GND | 1～3はSM3経由。RESET、STARTは別々のモーメンタリNO。4～5は放熱板の103JT-025。6～7は[抵抗下の常閉温度スイッチ5個](../../docs/main/wiring.pdf#page=8)を直列接続。RT1は基板用 |
| J10・W19 | 1 PI_HB、2 PI_GND、3・4 空き、5 PI_3V3、6 PI_RDY | Piの物理16（BCM23、出力）、14、空き2極、17、18（BCM24、入力）。U10・U12を介した往復。機体の電源系はGND共通 |
| J11 | 1 MISO、2 VCC、3 SCK、4 MOSI、5 RESET_N、6 GND | U9用2×3 ISP。2は電圧参照。電池、外部負荷、コイル給電を隔離した治具用。装着中の書換え禁止。PB4、PB5は通常時に別の機能を持つ |

## 遮断と再投入の条件

[監視処理](firmware/supervisor.c)と[マイコンの入出力](firmware/avr.c)を分けています。時間は4 ms周期での指令値です。接点や機体が止まった時刻は別に計測します。

R30＝17.8 kΩ、R31＝10 kΩの共通基準で、VCC＝5 VならU5の過電流は公称14.39 A、VB低下は23.38 V、STOP戻り低下は8.81 Vです。U9の電流判定は358カウント（約14 A）。U9の駆動中のVB下限は473カウント（約30 V）です。U5単独で電池の過放電は保護できません。

TH_LOOPはR74（2.2 kΩ）でプルアップし、常閉時約2.27 mA。過熱または断線で開くとR75・C44を介してQ9がCLEAR_Nを下げます。U9を介さず許可を外しますが、接点短絡、接着の剥離、熱遅れは検出できません。STOPの2接点は温度監視と別にコイル給電を切ります。

1. STOPの戻り2回路、低電圧、過電流をU5で判定。U5、[U6](https://www.st.com/resource/en/datasheet/stwd100.pdf)、Q5、Q9が共通のCLEAR_Nを落とし、U7のARMEDとRUNを非同期に解除します。U8はRUNと個別指令の両方が揃ったコイルだけを駆動します。U6は71～142 ms品。U9のWDIは監視周期が完了したときだけ反転します。周期超過は出力を止め、内蔵ウォッチドッグも更新しません。
2. 起動後と駆動を試みた後の10秒間は再投入を禁止。HBの遷移間隔が12～56 msで6回続き、電源・停止・温度・電流が範囲内、両ボタンが解放、ラッチが解除、MIDが公称3.55～6.98 V、BUSが公称1.46 V以下の状態が200 ms続くことを要求します。MIDの小さい電圧はD3、R7、R8による診断用です。
3. RESET → STARTの順に押下と解放を確認。各受付状態に入って160 ms以上経過後、80 ms以上2秒未満の押下と40 ms以上の解放が必要です。RESET解放の確定から10秒以内にSTARTを完了。ラッチ出力は次の周期で照合します。同時押し、貼り付き、駆動時の再押下は許可を取り消します。
4. K1を指令し、60 ms後にMIDの上昇とBUSの低電位を確認。K3とW11（4.7 Ω）で充電を始めます。K3指令から80 msでBUSがMIDの20%未満、160 msで50%未満、または合計600 msに達すると中止します。
5. K3指令後60 ms以降にBUSとVB・MIDの差がともに4.57 V以内で12 ms続くと補助を要求。R63～68の比較は EQN＝PRE / 14.2、EQP＝(BUS ＋ 1.2 × VCC) / 14.2 です。要求後20 ms経過し、VB・MID・BUSの相互差が0.508 V以内で20 ms安定したらK2を要求します。補助を要求して100 ms以内にこの判定が完了しない場合も中止します。K2指令後60 msでK3と補助を解除し、さらに200 ms監視してから80 msごとにRDYを反転します。
6. 異常時はコイル指令と許可を撤回します。信号復帰やSTOP解除で自動復帰しません。接点の溶着・溶断、残留電荷、外部発電、入力の短絡、共通電源の故障をすべて識別できる構成ではありません。電位の観測は機械連動の補助接点の代用にはなりません。PL・SILや安全機能の認証はありません。

[Pi側の参照処理](firmware/host.py)は制御ループから `Link.update` を単調増加する整数msで8 ms以下の間隔で呼ぶ想定です。操作者の権限と制御処理の健全性を `healthy` に含めます。RDYが非アクティブで `begin` が250 ms以上下がった後、新たな要求でHBを20 ms間隔で反転。RDYの初回LOWが早すぎる場合や60秒以内に60～108 msの間隔を4回確認できない場合、更新遅れ・権限喪失・パルス停止時にHBを止めます。独立した発振器でHBを継続させないでください。返す `bus_ready` は動力電源の状態だけです。GPIOへの出力、CAN、姿勢制御、運動の明示許可は上位系の担当です。

[ホスト結合テスト](../../tests/test_pwr1.py)は、Cの監視処理とPi側の参照処理を4 ms周期でつなぎます。ラッチの応答、接点側の電圧、信号の遅れを模擬し、STOP片側の一時開放、HB断、RDY断、操作権限の喪失を与えます。開始要求を保持した状態で遮断後も再投入しないことを確認します。RDY断は受信側の待ち時間に加え、HB停止をU9が検出するまで時間が掛かります。実機の停止時間の上限はこの試験から決められません。

## 校正と照合

- [ATmega328P-AU](https://www.microchip.com/en-us/product/ATmega328P)の内蔵RC 8 MHzを想定。CKOUT無効、BOD 4.3 V、外部発振子とブートローダは使いません。クロック設定と実周期を確認します。PB6とPB7をコイル指令に使います。
- AVCC基準の10ビットADC。定数 `BG_5V` は個体ごとにAVCC実測5.000 Vで取得する内部基準のカウントです。下の225は計算例。204～246の範囲を受け付けます。推定AVCCが4.70～5.30 Vの範囲外なら許可を解除します。電圧・電流・停止入力は基準値で補正し、NTCは生の比率で判定します。運転中の許可範囲は放熱板265～760、基板313～760カウント。投入前の下限はそれぞれ320と365です。単一B定数3435 Kなら高温側で放熱板約55 °C、基板約48 °Cで解除、再投入の受付はそれぞれ約47 °C、41 °C以下が目安です。実装状態で校正します。
- 基準のばらつき、分圧誤差、ADCのチャネル差、温度、配線降下、リレーの動作時間を含めた最悪条件を評価してください。公称の投入差0.508 Vでも経路が20 mΩなら25.4 Aです。差が1 Vなら50 Aとなり、HE-Vの容量性負荷の突入条件40 A未満を外れます。差電圧を指令時と接触時の両方で確認します。コイルの連続通電と過負荷時の遮断もメーカー条件に照らして判定します。

リポジトリ直下で実行する、書込みを伴わない確認手順です。C11、avr-gcc・avr-libc、KiCad 9と標準ライブラリが必要です。

```bash
make -C electronics/PWR1/firmware test
make -C electronics/PWR1/firmware avr BG_5V=225
uv run --locked python -m unittest discover -s tests -p test_pwr1.py
uv run --locked python tools/export_pwr1.py
```

生成した `out/main/PWR1/PWR1-assembly.html` はオフラインで使えます。例えばK2を選んで2番のLINK2を押すと、2番と3番の各2穴、計4点を確認できます。表裏の切替時は前方が右。印字の向きに合わせて180°回転もできます。隣の面にある部品は投影枠で示し、ネット表示は表示面と両面合計のパッド数を分けています。

[照合ツール](../../tools/export_pwr1.py)が回路図、基板、ピン割当、[搭載座標](../../src/tokoguma/onboard/pwr1_layout.csv)、部品表、実装位置、穴とネットを比較します。`out/main/PWR1/` にERC・DRC結果、回路図、各層図、両面の裸基板画像、実装位置、IPC-D-356と `review.json` が生成されます。KiCadを変更したら機体側の座標・取付高さ・部品表も更新します。製造用のリリースと実機での受入れは別途必要です。
