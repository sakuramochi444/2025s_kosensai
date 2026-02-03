# 2025年高専祭 - 身体連動型ダンジョンRPG

![System Overview](images/2025s_kosensai_full.png)

## プロジェクト概要

3つのプラットフォーム（マイコン・Python・Unity）が連携し、**加速度センサとカメラでの画像処理による物理的なインタラクション**を実現したダンジョンRPGゲーム。プレイヤーは剣を振り、魔法を放つことでモンスターと戦い、複数階層のダンジョンを攻略します。

- **マイコン（M5StickCPlus2）** - 加速度センサで剣の振り動作を検出
- **Python** - カメラで歩行・向きを検出、マイクで音声認識を行い、Unityに送信
- **Unity** - ゲーム本体、マイコン・Python両方からの入力を処理

## システムアーキテクチャ

```
┌─────────────────────────────────────────────────────────┐
│                    プレイヤー入力                        │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  M5StickCPlus2                 Camera                   │
│  (加速度センサ)              (ビデオ入力)                 │
│       │                          │                      │
│       └──→ Serial/BLE            │                      │
│             Python側             │                      │
│             (音声認識)            │                      │
│               │                  │                      │
│               └──→ UDP UDP ←─────┘                      │
│                   (向き・歩行)                           │
│                       ↓                                 │
│                   Unity                                 │
│                 (ゲーム処理)                             │
│                       ↓                                 │
│            マルチディスプレイ出力                         │
│            Display 1: 管理画面                           │
│            Display 2~5: プレイ画面                       │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

## 各コンポーネント

### 1. Micon Side（マイコン）

**デバイス**: M5StickCPlus2（ESP32ベース）

**機能**:
- 加速度センサで剣の振り動作を検出（閾値: 3.0G）
- BLE通信でUnity側に振り信号を送信
- リアルタイム状態表示（LCD）
- クールダウン機能（500ms）

**詳細**: [Micon_side/README.md](Micon_side/README.md)

### 2. Python Side（姿勢推定・音声認識）

**環境**: Python 3.8+ with YOLOv8

**機能**:
- YOLOv8 Pose による姿勢推定（COCO 17キーポイント）
- **歩行検出** - 足首の周期性をフィッティングで分析
- **向き推定** - 肩と鼻の位置から4方向判定（front/back/left/right）
- **音声認識** - Vosk によるオフライン音声認識
  - 対応ワード: "initiative"、"praxis"、"symbiose"
  - リアルタイム処理、低遅延
  - インターネット接続不要（オフライン動作）
- **シリアル通信** - ESP32マイコンからの信号受信
- UDP通信でUnity側にリアルタイム送信

**ファイル**:
- `motion_sound_syn.py` - 統合版（1カメラ）
- `recap.py` - デュアルカメラ版

**詳細**: [Python_side/README.md](Python_side/README.md)

### 3. Unity Side（ゲーム本体）

**エンジン**: Unity（C#）

**マルチディスプレイ対応**:
- Display 1: 管理画面
- Display 2~5: プレイ画面

**ゲームシステム**:

**🗺️ マップ・探索**
- 5階層ダンジョン
- ミニマップ（Playerの向き = 上方向）
- 敵: スライム、スケルトン、ゴーレム、ゴースト
- 宝箱: 固定位置出現

**⚔️ 戦闘システム**
- **武器 2種類**:
  - 剣（物理攻撃）- スライム・スケルトン有効
  - 杖（特殊攻撃）- ゴーレム・ゴースト有効
- **ステータス**: 体力、攻撃力、防御力、速度
- **ダメージ計算**: 攻撃力 - 防御力（最小1ダメージ保証）
- **速度システム**: 速度比に応じたターン制

**🎮 入力システム**
- **キーボード**: W/A/S/D（移動・向き変更）、SPACE（歩行開始）
- **Python連携**: UDP通信で向き・歩行信号を受信
- **マイコン連携**: BLE通信で剣の振り検出を受信

**詳細**: [Unity_side/README.md](Unity_side/README.md)

## 通信プロトコル

### BLE通信（マイコン ↔ Unity）

| 項目 | 値 |
|------|-----|
| Service UUID | `4fafc201-1fb5-459e-8fcc-c5c9c331914b` |
| Characteristic UUID | `beb5483e-36e1-4688-b7f5-ea07361b26a8` |
| 送信データ | `"s"`（Swing） |
| 送信条件 | 加速度 > 3.0G かつ クールダウン終了 |

### Python処理パイプライン

**リアルタイムデータフロー**（フレームレート 10fps）:

```
カメラ入力（640x480）
    ↓
YOLOv8 Pose推定 → 17キーポイント
    ↓
    ├─→ 下半身（15,16: 左右足首）
    │    ↓
    │    正弦波フィッティング → 歩行検出
    │    （相関係数 > 0.75 で判定）
    │    ↓
    ├─→ 上半身（0,5,6: 鼻・両肩）
    │    ↓
    │    X座標比較 → 向き推定
    │
    └─→ 並列処理：音声認識スレッド
         ↓
         マイク入力（16000Hz）
         ↓
         Vosk KaldiRecognizer
         ↓
         キーワード判定 → K/J/L
         
    ↓
UDP送信（0.75秒間隔）
```

**音声認識詳細**:
- **入力**: システムのデフォルトマイク
- **処理**: 継続的にリアルタイム認識
- **判定ロジック**: 最終結果（AcceptWaveform）でキーワードマッチ
  - 大文字小文字を区別しない検索
  - 部分一致で検出（例："initiative" が含まれたら `K`）
- **出力タイミング**: 認識結果確定時に即送信
- **エラー処理**: 認識失敗時は空文字を送信

### UDP通信（Python ↔ Unity）

| 項目 | 値 |
|------|-----|
| ホスト | `127.0.0.1`（ローカル） |
| ポート | `12345` |
| 送信形式 | CSV形式 |
| 送信間隔 | 0.75秒（歩行時） |

**送信フォーマット**:
```
<歩行信号>,<向き>,<音声認識>,<ESP32信号>
```

**送信例**:
```
SPACE,W,K,s
```

**各フィールド詳細**:

**1. 歩行信号** - 足首の周期分析
- `SPACE` - 歩行検出（スタート）
- 空文字 - 歩行停止時

**2. 向き信号** - 肩と鼻の位置関係
- `W` - 前方（Front）
- `A` - 左（Left）
- `S` - 後方（Back）
- `D` - 右（Right）

**3. 音声認識結果** - Vosk（オフライン音声認識）
- `K` - "initiative" 検出 → **魔法攻撃コマンド**
- `J` - "praxis" 検出 → **スキルコマンド**
- `L` - "symbiose" 検出 → **補助魔法**
- 空文字 - 認識なし

**音声認識の詳細**:
- **モデル**: Vosk（オフラインで動作、インターネット不要）
- **サンプルレート**: 16000 Hz
- **言語**: 英語
- **レイテンシ**: ほぼリアルタイム（遅延小）
- **認識方式**: 継続的にマイク入力を監視し、キーワードマッチング

**4. ESP32信号** - 剣の振り検出
- `s` - Swing（剣を振った）
- 空文字 - 信号なし

## セットアップ手順

### 前提条件
- Unity 6+
- Python 3.8+
- M5StickCPlus2 & USB接続環境
- 2台以上のウェブカメラ（推奨）
- マルチディスプレイ環境（5台推奨）

### マイコン側
1. Arduino IDE で M5Stack ボードを設定
2. `Micon_side/main.cpp` をコンパイル・書き込み
3. USB で PC に接続

### Python 側
```bash
cd Python_side
pip install -r requirements.txt
python motion_sound_syn.py
```

### Unity 側
1. Unity で `Unity_side` フォルダを開く
2. Build Settings でマルチディスプレイ対応を設定
3. Play / Build

## ファイルツリー

```
2025s_kosensai/
├── README.md
├── .gitignore
├── images/
│   ├── 2025s_kosensai_full.png
│   ├── 2025s_kosensai1.png
│   ├── 2025s_kosensai2.png
│   └── 2025s_kosensai3.png
├── Micon_side/
│   ├── README.md
│   └── main.cpp
├── Python_side/
│   ├── README.md
│   ├── motion_sound_syn.py
│   └── recap.py
└── Unity_side/
    ├── README.md
    ├── Test_map2-pre-main.sln
    ├── Assembly-CSharp.csproj
    ├── Assembly-CSharp-Editor.csproj
    ├── ProjectSettings/
    └── Assets/
        ├── Scripts/
        ├── Scenes/
        ├── Audios/
        ├── Images/
        ├── Prefab/
        ├── Materials/
        └── ...
```

## 開発チーム

2025年度 高専祭 出展作品

## 関連リンク

- [Unity Documentation](https://docs.unity.com)
- [YOLOv8 Pose Estimation](https://docs.ultralytics.com/tasks/pose/)
- [M5Stack Documentation](https://docs.m5stack.com/)
- [Vosk Speech Recognition](https://github.com/alphacep/vosk-api)
