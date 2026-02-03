# Micon Side - 剣の振り検出コントローラ

M5StickCPlus2 を使用した加速度センサ検出ベースの剣の振り判定デバイス。BLE通信でUnity側に剣の振り動作を送信。

## 概要

- **デバイス**: M5StickCPlus2
- **通信方式**: BLE（Bluetooth Low Energy）
- **主機能**: 加速度センサによる剣の振り検出とUnityへの信号送信

## 主要機能

### BLE通信
- **デバイス名**: `SwordController`
- **Service UUID**: `4fafc201-1fb5-459e-8fcc-c5c9c331914b`
- **Characteristic UUID**: `beb5483e-36e1-4688-b7f5-ea07361b26a8`
- 通知機能でUnity側に"s"（Swing）を送信

### 加速度センサ検出
- **検出閾値**: 3.0 G（加速度の大きさ）
- **クールダウン**: 500ms（同じ検出までの最小間隔）
- 加速度の合力を計算し、閾値を超えた場合にスイング判定

### UI表示
- **向き**: 横向き表示（回転度 = 1）
- **ステータス表示**:
  - 初期状態: "BLE Sword"
  - 接続中: "Status: Connected"
  - 非接続: "Status: Wait..."
  - クールダウン中: "Status: Cooldown"
  - 準備完了: "Status: Ready"
- **加速度値**: "Power: X.XX" でリアルタイム表示
- **スイング検出**: "SWING!!" で表示

## 操作

- **ボタンA**: デバイスを再起動

## 通信プロトコル

- **送信データ**: `"s"`（剣の振り検出時）
- **送信タイミング**: クールダウン期間を除き、加速度 > 3.0 G で即座に送信
- **受信**: Unityからの指示は実装なし

## ハードウェア仕様

- **IMU**: M5StickCPlus2 内蔵加速度センサ
- **電源**: M5StickCPlus2 内蔵バッテリー
- **ディスプレイ**: M5StickCPlus2 LCD（240x135）

## 開発環境

- **マイコン**: ESP32（M5StickCPlus2）
- **言語**: C++
- **ライブラリ**: 
  - M5Stack
  - BLE（BluetoothLE）
