# 2025年高専祭 - マイコン × Python × Unityによる加速度センサ連携ダンジョンRPG

![System Overview](images/2025s_kosensai_full.png)

## プロジェクト概要

3つのプラットフォーム（マイコン・Python・Unity）が連携し、**加速度センサによる物理的なインタラクション**を実現したダンジョンRPGゲーム。プレイヤーは剣を振ってモンスターと戦い、複数階層のダンジョンを攻略します。

- **マイコン（M5StickCPlus2）** - 加速度センサで剣の振り動作を検出
- **Python** - ビデオカメラで歩行・向きを検出し、Unityに送信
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

### UDP通信（Python ↔ Unity）

| 項目 | 値 |
|------|-----|
| ホスト | `127.0.0.1`（ローカル） |
| ポート | `12345` |
| 送信形式 | JSON |

**送信例**:
```json
{
  "action": "SPACE",
  "direction": "front",
  "walking": true,
  "walk_score": 0.85
}
```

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

## ライセンス

このプロジェクトは教育目的です。

## 関連リンク

- [Unity Documentation](https://docs.unity.com)
- [YOLOv8 Pose Estimation](https://docs.ultralytics.com/tasks/pose/)
- [M5Stack Documentation](https://docs.m5stack.com/)
- [Vosk Speech Recognition](https://github.com/alphacep/vosk-api)
