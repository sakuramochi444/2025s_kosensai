# Unity Side - ダンジョンRPGゲーム

マイコン・Pythonと連携し、加速度センサを用いた物理的インタラクションが可能なダンジョンRPGゲーム。

## プロジェクト構成

### ビルド・プロジェクト設定
- **Test_map2-pre-main.sln** - Visual Studio ソリューションファイル
- **Assembly-CSharp.csproj** - ランタイムスクリプト
- **Assembly-CSharp-Editor.csproj** - エディタ拡張スクリプト

### Assets
- **Scripts/** - ゲームロジック実装
- **Scenes/** - ゲームシーン
- **Audios/** - BGM・SE（clear, damage, heal, kyouka, rod, roto, start, yoke）
- **Images/** - ゲーム画面・キャラクター画像
- **Prefab/** - プリファブオブジェクト
- **Materials/** - マテリアル設定
- **Fonts/** - UI用フォント
- **GhostCharacter_Free/** - キャラクターモデル・テクスチャ
- **Settings/** - プロジェクト設定

## ゲームシステム

### マップ・探索
- **マルチディスプレイ対応**
  - Display 1: 管理画面
  - Display 2~5: プレイ画面
- **5階層ダンジョン** - 階層間の移動可能
- **敵の挙動**
  - 固定出現位置からランダムウォーク
  - Playerが視野内に入ると追跡
  - Player接触で戦闘シーン遷移
- **宝箱** - 固定位置出現、接触時に自動回収
- **ミニマップ** - 画面左上に表示（Playerの向き = 上方向）

### キャラクター・ステータス
- **ステータス要素**
  - 体力（HP）
  - 攻撃力
  - 防御力
  - 速度
- **攻撃ダメージ計算**
  - ダメージ = 攻撃力 - 防御力
  - 最小保証ダメージ = 1
- **速度システム** - 速度比に応じたターン制度
  - Player ターン数 = Playerの速度 ÷ Enemyの速度

### 戦闘システム
- **敵タイプ（4種類）**
  - スライム（物理弱点）
  - スケルトン（物理弱点）
  - ゴーレム（特殊弱点）
  - ゴースト（特殊弱点）
- **武器体系**
  - **剣（物理攻撃）** - スライム・スケルトン有効
  - **杖（特殊攻撃）** - ゴーレム・ゴースト有効
    - 弱点以外の攻撃は無効
- **杖の特殊効果**
  - 強化 - 次の杖攻撃を3倍にする
  - 攻撃 - 通常の特殊攻撃
  - 回復 - 1戦闘につき1回限定

### 入出力操作
- **キーボード操作**
  - **W/A/S/D** - 移動・向き変更
  - **SPACE** - 歩行開始
- **加速度センサ連携**
  - マイコン経由で加速度情報を取得
  - 剣の振り動作を検知
- **マイコン通信** - Python側からの制御信号にも対応

## ファイル構成

```
Unity_side/
├── Test_map2-pre-main.sln
├── Assembly-CSharp.csproj
├── Assembly-CSharp-Editor.csproj
├── ProjectSettings/          # Unity プロジェクト設定
└── Assets/
    ├── Scripts/              # ゲームロジック
    ├── Scenes/               # ゲームシーン
    ├── Audios/               # サウンドファイル
    ├── Images/               # テクスチャ・画像
    ├── Prefab/               # プリファブ
    ├── Materials/            # マテリアル
    ├── Fonts/                # フォント
    ├── GhostCharacter_Free/  # キャラクターアセット
    └── Settings/             # 設定ファイル
```

## 開発環境

- **Unity** - ゲームエンジン
- **C#** - スクリプト言語
- **Visual Studio** - IDE