# Python Side - 姿勢推定・音声認識・動作検出

YOLOv8 ポーズ推定を使用した歩行・向き検出とUnity連携。複数カメラからの入力と音声認識に対応。

## 概要

- **姿勢推定**: YOLOv8 Pose（COCO 17キーポイント）
- **通信**: UDP（Unityへ向き・歩行信号を送信）
- **シリアル通信**: ESP32マイコンからの加速度情報受信
- **音声認識**: Vosk（オフライン音声認識）

## ファイル構成

### motion_sound_syn.py
統合版：1台のカメラで全身姿勢推定、音声認識対応

**主要機能:**
- **YOLOv8 Pose** - 単一カメラから全身のキーポイント検出
- **歩行検出** - 両足首(ankle)の周期性を正弦波フィッティングで分析
  - 信頼度閾値: 0.75（相関係数）
  - 周期検出で歩行リズムを推定
  - UDP送信間隔: 0.5秒
- **向き推定** - 鼻・両肩の相対位置から4方向判定
  - front/back/left/right
- **音声認識** - Vosk を使用したオフライン音声認識
- **GUI表示** - Tkinter/Matplotlib でリアルタイム分析表示
- **シリアル通信** - ESP32から "s" 信号を受信（剣の振り検出）

### recap.py
デュアルカメラ版（高精度）：上半身・下半身を別カメラで分析

**主要機能:**
- **カメラ 0** - 下半身用（歩行検出）
- **カメラ 1** - 上半身用（向き・顔認識）
- **同じ姿勢推定ロジック** - motion_sound_syn.py と同様
- **GUI拡張** - 2画面表示で同時監視
  - 左側: 上半身/向き分析
  - 右側: 下半身/歩行分析

## キー概念

### Analyze クラス
姿勢データ分析エンジン

**メソッド:**
- `analyze_walk()` - 足首の高さ変化から歩行検出
  - 左右足首Y座標の周期性を分析
  - 正弦波フィッティング（scipy.optimize.curve_fit）
  - 相関係数 > 0.75 で歩行と判定
- `analyze_facing()` - 肩と鼻の位置関係から向き推定
  - 左肩・鼻・右肩のX座標比較
  - front/back/left/right の4方向

### 歩行周期計算
$$ \text{Period} = \frac{1}{f} $$
ここで $f$ は正弦波フィッティングの周波数

### UDP 送信
- **ポート**: 12345（デフォルト）
- **データ形式**: JSON
  - `{"action": "SPACE"}` - 歩行開始
  - `{"action": "W"}` - 前方
  - `{"action": "A"}` - 左
  - `{"action": "S"}` - 後方
  - `{"action": "D"}` - 右

## 使用ライブラリ

```
cv2 (OpenCV)          - ビデオ入力・画像処理
ultralytics (YOLO)    - YOLOv8 ポーズ推定
numpy                 - 数値計算
scipy                 - 曲線フィッティング
tkinter               - GUI
matplotlib            - グラフ表示
sounddevice           - 音声入力
vosk                  - オフライン音声認識
serial                - シリアル通信
socket                - UDP通信
```

## 実行

### motion_sound_syn.py（推奨）
```bash
python motion_sound_syn.py
```

### recap.py（デュアルカメラ）
```bash
python recap.py
```

## 設定パラメータ

- **fps**: フレームレート（デフォルト: 10）
- **pick_frame**: 分析対象フレーム数（デフォルト: 30）
- **th**: 歩行判定の信頼度閾値（デフォルト: 0.75）
- **udp_port**: UDP送信ポート（デフォルト: 12345）
- **vosk_rate**: 音声認識サンプルレート（デフォルト: 16000 Hz）

## 開発環境

- **言語**: Python 3.8+
- **主要フレームワーク**: YOLOv8, OpenCV, Tkinter
- **音声モデル**: Vosk（オフライン動作）
