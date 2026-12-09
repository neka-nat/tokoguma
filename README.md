# tokoguma — 3Dプリント4脚ロボット (RobStride RS02 × 12 / Raspberry Pi 5)

フレームをすべて FDM 3D プリントで作り、それ以外は市販品で構成した 12 自由度 4 脚ロボットのパラメトリック CAD ([build123d](https://github.com/gumyr/build123d))。

![overview](docs/img/robot_iso.png)

| | |
|---|---|
| アクチュエータ | RobStride RS02 × 12 (ドライバ内蔵 QDD, 17 N·m peak) |
| 電源 | マキタ 40Vmax BL4040 → RobStride Power Board (4 分岐・プリチャージ・非常停止) |
| 制御 | Raspberry Pi 5 + RobStride USB-CAN HUB (脚ごとに 1 バス) + BNO085 |
| サイズ / 質量 | 立位で約 645 × 346 × 370 mm (胴体+股部の長さ 543 mm) / 約 9.7 kg |
| 脚 | 大腿 180 + 下腿 180 mm、HFE/KFE 同軸配置 + 平行リンク膝 |
| 造形品 | 15 種 32 個、ベッド 220×220×250 mm 以上 |

## ドキュメント

- [docs/design.md](docs/design.md) — 設計書 (部品選定理由、機構、負荷見積り、造形条件、検証、既知の制約)
- [docs/assembly.md](docs/assembly.md) — **図解の組立手順書**(工程ごとの分解図 + 部品表 + 確認項目) ※図も本文も自動生成
- [docs/harness.md](docs/harness.md) — 配線系統と経路
- [docs/bom.md](docs/bom.md) — BOM (造形品 / 購入品 / ねじ類 / **ハーネス切断長**) ※自動生成

## 生成物 (`out/`)

| パス | 内容 |
|---|---|
| `out/step/tokoguma_assembly.step` | 全体アセンブリ (購入品の簡易モデルとハーネス込み、色・名前付き) |
| `out/step/leg_module_left.step` | 脚モジュール単体 |
| `out/step/parts/*.step` | 造形部品 15 種 (設計座標) |
| `out/stl/*.stl` | 造形部品 (**造形姿勢**、ベッド面 z=0) |
| `out/bom/*.csv` | BOM 4 種 (造形品 / 購入品 / ねじ / ハーネス) |
| `out/check_report.txt` | 干渉チェックの記録 |

## 使い方

```bash
uv sync
uv run tokoguma info     # 主要寸法と質量見積り
uv run tokoguma build    # STEP / STL / GLB / BOM / docs/bom.md を再生成 (約1分)
uv run tokoguma check    # 関節可動範囲での干渉チェック (約5分)
uv run tokoguma guide    # 図解の組立手順書 docs/assembly.md と docs/img/assembly を再生成 (Blender 4 以降、約7分)
./tools/render_all.sh    # docs/img の外観レンダリング (Blender 4 以降)
```

寸法を変えるときは `src/tokoguma/params.py` を編集して `build` → `check` を実行する。BOM・ハーネス長・STL はすべて追従する。

## コード構成 (`src/tokoguma/`)

| ファイル | 役割 |
|---|---|
| `params.py` | 全寸法の定義 (RS02 の取付寸法は公式 STEP から実測) |
| `vendor.py` | 購入品の簡易モデル (RS02, 電源ボード, CAN ハブ, Pi 5, バッテリ ほか) |
| `parts_leg.py` | 脚の造形部品 (yoke_in / yoke_out / thigh / crank / shank) |
| `parts_body.py` | 胴体の造形部品 (bulkhead / tub / deck / cable_tray / lid / seat_spacer) |
| `layout.py` | 電装品の配置、取付穴・コネクタ位置 |
| `kin.py` | 脚の運動学 (平行リンク)、IK |
| `assembly.py` | 脚モジュールと全体のアセンブリ |
| `harness.py` | ハーネス経路の定義、長さ算出、3D モデル |
| `bom.py` | BOM 生成 |
| `checks.py` | 干渉チェック |
| `guide.py` | 組立図の基盤 (分解シーン → Blender レンダリング → バルーン・矢印の合成) |
| `guide_steps.py` | 組立手順の定義 (工程ごとのシーンと本文) |
| `guide_doc.py` | `docs/assembly.md` の生成 |

## 出典

RS02 / Power Board / USB-CAN HUB の寸法は RobStride 公式リポジトリ [RobStride/Product_Information](https://github.com/RobStride/Product_Information) の STEP・マニュアルに基づく。Raspberry Pi 5、Pololu D36V50F5、AMASS XT30(2+2) は各社の公式図面による。バッテリアダプタ・ロッドエンド・ゴム足は汎用品の想定寸法 (design.md §6)。
