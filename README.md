# MediaPipeMocap

Web カメラや動画ファイルから MediaPipe Pose で人の動きを推定し、
ボーンアニメーションとして書き出すスタンドアロンツール。

外部の3DCGツール（Blender等）や各種ゲームエンジンにそのまま持っていける
標準形式（glTF）で出力するので、特定のエンジンに依存しません。

## ダウンロード

- **Windows・すぐ使いたい方**: [Releases](../../releases) から `MediaPipeMocap-win.zip`
  をダウンロードして展開し、`MediaPipeMocap.exe` を実行（Python不要）
- **ソースから実行したい方**: 下記「セットアップ」を参照

## ライセンス

MIT License（[LICENSE](LICENSE) 参照）。自由に使用・改変・再配布できます。

## セットアップ

**対応 Python バージョン: 3.9〜3.13**（mediapipe が対応している範囲。
最新すぎる Python だと mediapipe の wheel がまだ無いことがあるので、
`pip install` が失敗する場合は 1 つ前のバージョンを試してください）。

```
pip install -r requirements.txt
python main.py
```

または `run.bat` をダブルクリック（`py` ランチャーがあれば `py -3`、無ければ
`python` を自動的に使う）。

※ 複数の Python がインストールされている環境で `pip install` した Python と
実行する Python が食い違うと、mediapipe が見つからずエラーになります。
起動時にエラーダイアログが出た場合は、そこに表示される `sys.executable` を
確認してください。
※ 初回実行時に姿勢推定モデル (`models/pose_landmarker_full.task`, 約9MB) を
自動ダウンロードする。

## 使い方

1. 入力ソースを選ぶ
   - **Web カメラ**: 「検出」でカメラを列挙してから選択 →「録画開始」→ 動く →
     「停止」（またはプレビューで Q キー）
   - **動画ファイル**: ファイルを選んで「処理開始」（全フレーム自動処理。
     途中で「停止」を押せばそこまでのフレームで打ち切れる）
2. 出力形式を選んで「保存…」
   - **glTF (.gltf + .bin + .png)** — 汎用。Blender や各種エンジンで読める。
     棒人間の代用スキンメッシュを同梱するので、そのままスキニング再生できる。
   - **PRISMEngine (.skel + .anim)** — PRISMEngine のネイティブ形式を直接出力。
     メッシュは含まない。

## リターゲット（キャラクターモデルへの適用）

キャプチャした動きを、ボーン入りのキャラクターモデル（.gltf）に転写できます。

1. キャプチャ後（または「保存…」で出力される `.mocapdata.json` を後から読み込んで）、
   メイン画面の「リターゲット…」を押す
2. ターゲットモデルの `.gltf` を読み込む（Blender で
   「glTF Separate (.gltf + .bin)」形式でエクスポートしたもの。.glb は非対応）
3. 「名前から推測」でマッピング候補を出し、内容を確認・修正する
   （Mixamo 標準リグなら 21 ジョイント全て自動で埋まります）
4. 出力形式を選ぶ:
   - **.anim 単体** — PRISMEngine 向け。ターゲットの既存 .skel と組で使う
   - **統合 .gltf** — モデルのメッシュ・マテリアルごと 1 セット出力。
     Blender や他エンジンにそのまま持っていける

補足:
- マッピングは「マッピング保存…」で `<モデル名>.retarget.json` として保存でき、
  同じモデルを読み込むと自動で読み込みを提案します
- 未割当のボーン（指など、ソース側に対応が無い部位）はバインドポーズのまま
  固定されます（壊れない・意図した挙動）
- ボーンのロール軸がズレて曲がる方向がおかしい場合は、各行の「ひねり補正°」で
  ボーン軸まわりの回転角を手動調整してください
- ルート移動量はソース（メートル）とターゲットのスケール差を
  Hips↔Head 距離比で自動補正します（手動上書き可）

## PRISMEngine への取り込み（glTF 経由・推奨）

1. 出力した `<name>.gltf` / `<name>.bin` / `white.png` を
   `CG2_0_1/Project/Assets/Models/Mocap/<name>/` にコピー
2. `cd Project && python tools/Python/cook_assets.py`
3. `Resources/Models/Mocap/<name>/` に `.mesh` / `.skel` / `.mat` / `.anim` が生成される
4. `AnimatedModelInstance` で通常のアニメーション付きモデルとして読み込める

## スケルトン構成（21 ジョイント）

```
Hips ─ Spine ─ Chest ─ Neck ─ Head
  │              ├─ LeftClavicle ─ LeftShoulder ─ LeftElbow ─ LeftWrist
  │              └─ RightClavicle ─ RightShoulder ─ RightElbow ─ RightWrist
  ├─ LeftUpLeg ─ LeftKnee ─ LeftAnkle ─ LeftToe
  └─ RightUpLeg ─ RightKnee ─ RightAnkle ─ RightToe
```

Neck / Clavicle は MediaPipe に対応ランドマークが無いため、Chest から
鼻・肩ランドマークへの内分点として合成している（`rig.py` の
`NECK_LERP_T` / `CLAVICLE_LERP_T`）。実測ではない近似値。

## 制約・コツ

- **バインドポーズ = 録画の最初のフレーム**。録画開始時は正面を向いて
  手足を軽く広げて立つ（A ポーズ気味）ときれいに出ます。
- 単眼カメラ推定のため **ひねり（twist/roll）は取れません**。
  ボーン方向の一致（swing）のみ再現します。胴体（Hips/Chest）だけは
  左右の肩・腰のラインから向きを推定するためひねりも入ります。
- 深度（前後方向）の精度は粗めです。カメラに対して大きく前後する動きは
  ブレやすいので、Blender 等での事後調整を想定してください。
- 全身がフレームに収まっていないフレームは自動でスキップされます。

## 開発者向け: exe ビルド

```
pip install -r requirements.txt
pip install pyinstaller
python build_exe.py
```

`dist/MediaPipeMocap/` にフォルダ一式（exe + DLL + モデル保存用ディレクトリ）
が生成される。配布時はこのフォルダごと zip にする。

`--onedir` 形式を採用している（`--onefile` は毎回一時フォルダへ展開されるため、
姿勢推定モデルの自動ダウンロード先が実行のたびに変わってしまい相性が悪い）。
