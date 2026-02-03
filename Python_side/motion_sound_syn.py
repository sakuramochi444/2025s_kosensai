# cap_modified_timer_0.5s.py (歩行中0.5秒ごと送信 版)

import cv2
from ultralytics import YOLO
import numpy as np
import tkinter as tk
from tkinter import ttk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit
import time
import threading
import sys
import socket # UDP通信のためにインポート

import queue
import json
import sounddevice as sd
from vosk import Model, KaldiRecognizer

import serial
# ----------------------------
# Keypoint index definitions (COCO 17 keypoints)
# ----------------------------
UPPER_BODY_IDX = {
    0: "nose",
    5: "left_shoulder",
    6: "right_shoulder"
}

LOWER_BODY_IDX = {
    15: "left_ankle",
    16: "right_ankle"
}

# ----------------------------
# Analyzer class
# ----------------------------
class Analyze:
    def __init__(self, th=0.75, pick_frame=30):
        self.th = th
        self.pick_frame = pick_frame

    def normalize(self, y):
        y = np.array(y, dtype=float)
        if np.ptp(y) == 0:
            return np.zeros_like(y)
        return (y - np.min(y)) / (np.max(y) - np.min(y) + 1e-8)

    def sin_func(self, t, A, f, phi, offset):
        return A * np.sin(2 * np.pi * f * t + phi) + offset

    def analyze_walk(self, lower_lm_queue, fps):
        # expects queues of length pick_frame
        left = np.array(lower_lm_queue['left_ankle'], dtype=float)
        right = np.array(lower_lm_queue['right_ankle'], dtype=float)

        # if all zeros (not initialized), return defaults
        if np.all(left == 0) and np.all(right == 0):
            diff = np.zeros_like(left)
            return {"is_walking": False, "score": 0.0, "period": None, "diff": diff, "fitted": diff}

        left_n = 1.0 - self.normalize(left)
        right_n = 1.0 - self.normalize(right)
        diff = right_n - left_n
        diff = self.normalize(diff)

        t = np.arange(len(diff)) / fps

        A0 = float(np.std(diff)) if diff.size > 0 else 0.0
        p0 = [A0 if A0 > 1e-6 else 0.01, 1.0, 0.0, float(np.mean(diff))]

        try:
            popt, _ = curve_fit(self.sin_func, t, diff, p0=p0, maxfev=20000)
            fitted = self.sin_func(t, *popt)
        except Exception:
            fitted = diff.copy()
            return {"is_walking": False, "score": 0.0, "period": None, "diff": diff, "fitted": fitted}

        # protect against NaN
        if np.isnan(fitted).any() or np.isnan(diff).any():
            return {"is_walking": False, "score": 0.0, "period": None, "diff": diff, "fitted": fitted}

        corr = float(np.corrcoef(diff, fitted)[0, 1]) if diff.size > 1 else 0.0
        if np.isnan(corr):
            corr = 0.0
        period = None
        try:
            period = float(1.0 / popt[1]) if abs(popt[1]) > 1e-6 else None
        except Exception:
            period = None

        is_walking = corr > self.th

        return {"is_walking": is_walking, "score": corr, "period": period, "diff": diff, "fitted": fitted}

    def analyze_facing(self, upper_lm_queue, frame_width):
        # upper_lm_queue entries are [x, y, conf]
        ls = upper_lm_queue['left_shoulder'][0]
        rs = upper_lm_queue['right_shoulder'][0]
        nose = upper_lm_queue['nose'][0]

        # # if not enough confidence
        if ls[0] > nose[0] > rs[0]:
            return 'front'
        if  ls[0] < nose[0] < rs[0]:
            return 'back'
        if ls[0] < nose[0] and rs[0] < nose[0]:
            return 'left'
        else:
            return 'right'
        # nose_conf = nose[2]

        # if abs(dx_norm) < 0.03:
        #     return 'front' if nose_conf > 0.25 else 'back'
        # else:
        #     dx_norm = (ls[0] - rs[0]) / max(frame_width, 1)
        #     return 'left' if dx_norm > 0 else 'right'

# ----------------------------
# WalkGUI: supports GUI and headless modes
# ----------------------------
class WalkGUI:
    def __init__(self, model_path='yolov8n-pose.pt', fps=10, pick_frame=30, th=0.75, view=True, udp_port=12345,vosk_model_path="model", vosk_rate=16000):
        self.fps = float(fps)
        self.pick_frame = int(pick_frame)
        self.view = bool(view)
        self.running = False

        self.analyzer = Analyze(th, pick_frame)

        # queues
        self.upper_lm_queue = {name: [[0.0, 0.0, 0.0] for _ in range(self.pick_frame)] for name in UPPER_BODY_IDX.values()}
        self.lower_lm_queue = {name: [0.0 for _ in range(self.pick_frame)] for name in LOWER_BODY_IDX.values()}

        # shared result
        self.result = {"walking": False, "score": 0.0, "period": None, "facing": 'unknown', "diff": None, "fitted": None}

        # --- [ここから変更] ---
        # 1. 最後にSPACEを送信した時刻を記録する変数
        self.last_space_send_time = 0.0
        # 2. SPACEを送信する間隔（秒）
        self.walk_signal_interval = 0.75 # [★ 1.0 から 0.5 に変更 ★]
        # --- [変更ここまで] ---

        # capture
        self.cap = cv2.VideoCapture(1)
        if not self.cap.isOpened():
            raise RuntimeError('Cannot open camera')

        # load model (may download if needed)
        self.model = YOLO(model_path)

        # --- ESP32 Serial Init (Receive Only) ---
        try:
            self.ser = serial.Serial('COM256', 115200, timeout=0.1)  # ポートは環境に合わせて変更
            print("[Serial] ESP32 connected on COM3 @115200")
        except Exception as e:
            print(f"[Serial ERROR] {e}")
            self.ser = None

        self.esp_message = ""  # ESP32からの最新メッセージ保持

        # UDPソケットの初期化
        self.udp_ip = "127.0.0.1" # ローカルホスト (同一PC)
        self.udp_port = int(udp_port)
        self.sock = socket.socket(socket.AF_INET, # Internet
                                  socket.SOCK_DGRAM) # UDP
        print(f"UDP送信先: {self.udp_ip}:{self.udp_port}")

        self.running = True

        # VOSK 関連初期化（__init__ 内）
        print("Loading Vosk model:", vosk_model_path)
        self.audio_q = queue.Queue()
        self.vosk_model = None
        self.rec = None
        self.sd_stream = None
        self.audio_thread = None

        # load model (may raise) -- guard and report
        try:
            self.vosk_model = Model(vosk_model_path)
            self.rec = KaldiRecognizer(self.vosk_model, vosk_rate)
        except Exception as e:
            print(f"[VOSK] Model load error: {e}", file=sys.stderr)
            # 続行するなら self.rec は None のままにして、音声関連をスキップする判定にする

        # start sounddevice stream (guarded)
        if self.rec is not None:
            try:
                def audio_callback(indata, frames, time, status):
                    if status:
                        print(f"[Audio] status: {status}", file=sys.stderr)
                    try:
                        self.audio_q.put(bytes(indata))
                    except Exception as e:
                        print(f"[Audio] queue put error: {e}", file=sys.stderr)

                self.sd_stream = sd.RawInputStream(
                    samplerate=vosk_rate,
                    blocksize=8000,
                    dtype='int16',
                    channels=1,
                    callback=audio_callback
                )
                self.sd_stream.start()
                print("[Audio] input stream started")
            except Exception as e:
                print(f"[Audio] RawInputStream start error: {e}", file=sys.stderr)
                self.sd_stream = None

        # start audio thread if stream/recognizer available
        if self.rec is not None and self.sd_stream is not None:
            self.audio_thread = threading.Thread(target=self._audio_loop, daemon=True)
            self.audio_thread.start()
            print("[Audio] recognition thread started")
        else:
            print("[Audio] recognition disabled (no model or no input stream)", file=sys.stderr)
        self.audio_message = ""

        # GUI objects will be created if view True
        if self.view:
            self._init_gui()

        # start main loop in thread to allow clean shutdown
        # self.running = True
        if self.view:
            # use Tkinter's mainloop; start update with after
            self.window.after(0, self._periodic_update)
            try:
                self.window.mainloop()
            except KeyboardInterrupt:
                self.stop()
        else:
            # headless mode blocking loop
            try:
                while self.running:
                    self._single_update()
                    time.sleep(1.0 / self.fps)
            except KeyboardInterrupt:
                self.stop()

    # ----------------------------
    # GUI init
    # ----------------------------
    def _init_gui(self):
        self.window = tk.Tk()
        self.window.title('Walk Analysis GUI (YOLOv8 Pose)')
        self.window.geometry('1200x700')
        self.window.protocol('WM_DELETE_WINDOW', self.stop)

        # video display
        self.video_label = tk.Label(self.window)
        self.video_label.place(x=10, y=10)

        # score
        tk.Label(self.window, text='Walk Score').place(x=950, y=30)
        self.score_var = tk.DoubleVar(value=0.0)
        self.score_bar = ttk.Progressbar(self.window, orient='horizontal', length=200, mode='determinate', variable=self.score_var, maximum=1.0)
        self.score_bar.place(x=950, y=60)

        self.status_label = tk.Label(self.window, text='status', font=('Arial', 16))
        self.status_label.place(x=950, y=120)
        self.direction_label = tk.Label(self.window, text='direction', font=('Arial', 16))
        self.direction_label.place(x=950, y=170)

        # plot area
        self.fig, self.ax = plt.subplots(figsize=(5, 2))
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.window)
        self.canvas.get_tk_widget().place(x=10, y=400)

    # ----------------------------
    # Single-step update (no GUI scheduling)
    # ----------------------------
    def _single_update(self):
        if not self.running:
            return False

        ret, frame = self.cap.read()
        if not ret:
            self.stop()
            return False

        try:
            results = self.model(frame, verbose=False)
        except Exception as e:
            # model inference error: keep running but skip this frame
            print('Model inference error:', e, file=sys.stderr)
            return True

        h, w = frame.shape[:2]

        # 検出結果をローカル変数に保持
        current_facing = 'unknown'
        current_walking = False

        if results and len(results) > 0 and hasattr(results[0], 'keypoints') and results[0].keypoints is not None:
            try:
                kpts = results[0].keypoints.data[0].cpu().numpy()
            except Exception:
                kpts = None

            if kpts is not None and kpts.shape[0] >= 17:
                # update queues
                for idx, name in UPPER_BODY_IDX.items():
                    self.upper_lm_queue[name].insert(0, [float(kpts[idx][0]), float(kpts[idx][1]), float(kpts[idx][2])])
                    self.upper_lm_queue[name].pop()

                for idx, name in LOWER_BODY_IDX.items():
                    self.lower_lm_queue[name].insert(0, float(kpts[idx][1]))
                    self.lower_lm_queue[name].pop()

                walk = self.analyzer.analyze_walk(self.lower_lm_queue, self.fps)
                facing = self.analyzer.analyze_facing(self.upper_lm_queue, w)

                # 検出結果を変数に格納
                current_walking = walk['is_walking']
                current_facing = facing

                # update shared result
                self.result.update({
                    'walking': walk['is_walking'],
                    'score': walk['score'],
                    'period': walk['period'],
                    'facing': facing,
                    'diff': walk['diff'],
                    'fitted': walk['fitted']
                })

                # draw on frame
                for idx in UPPER_BODY_IDX.keys():
                    conf = float(kpts[idx][2])
                    if conf > 0.3:
                        cv2.circle(frame, (int(kpts[idx][0]), int(kpts[idx][1])), 6, (0, 0, 255), -1)

                for idx in LOWER_BODY_IDX.keys():
                    conf = float(kpts[idx][2])
                    if conf > 0.3:
                        cv2.circle(frame, (int(kpts[idx][0]), int(kpts[idx][1])), 6, (0, 255, 0), -1)

        # --- UDP送信処理 (歩行中は (0.5) 秒ごと) ---
        message = ""
        current_time = time.time() # 現在時刻を取得
        
        # 1. 向き (W, A, S, D)
        if current_facing == 'front':
            message = "W"
        elif current_facing == 'left':
            message = "A"
        elif current_facing == 'back':
            message = "S"
        elif current_facing == 'right':
            message = "D"
        else:
            message = "NONE" # 向きが不明な場合
            
        # 2. 歩行 (SPACE)
        send_space_signal = False
        if current_walking:
            # (現在歩行中)
            # 現在時刻が「最後に送信した時刻 + (0.5) 秒」を超えているか
            if (current_time - self.last_space_send_time) > self.walk_signal_interval:
                send_space_signal = True
                self.last_space_send_time = current_time # 送信時刻を更新
        # (else: current_walkingがFalseなら何もしない)
            
        if send_space_signal:
            message += ",SPACE"
        else:
            message += ",NONE"

        # ---- ESP32 Serial Receive ----
        if self.ser is not None and self.ser.in_waiting > 0:
            try:
                line = self.ser.readline().decode(errors='ignore').strip()
                if line != "":
                    self.esp_message = line  # 最新を保存
                    print(f"[ESP32] {self.esp_message}")
            except Exception as e:
                print(f"[Serial Read ERROR] {e}")

            
        # 3. 送信 (UTF-8エンコード)
        try:
            # 送信内容の統合
            message += f",{self.audio_message},{self.esp_message}"

            print(message)
            self.sock.sendto(message.encode('utf-8'), (self.udp_ip, self.udp_port))
            
            if self.audio_message != "":
                self.audio_message = ""
        
            if self.esp_message != "":
                self.esp_message = ""
        except Exception as e:
            print(f"UDP送信エラー: {e}", file=sys.stderr)
        
        # --- [修正ここまで] ---

        # if GUI mode, display frame and update widgets
        if self.view:
            # update score and direction
            self.score_var.set(self.result['score'])
            self.status_label.config(text=f"Walking: {self.result['walking']}  Score: {self.result['score']:.2f}")
            self.direction_label.config(text=f"Facing: {self.result['facing']}")

            # update plot
            self.ax.clear()
            if self.result['diff'] is not None:
                self.ax.plot(self.result['diff'], label='diff')
            if self.result['fitted'] is not None:
                self.ax.plot(self.result['fitted'], label='fitted')
            self.ax.legend()
            self.canvas.draw()

            # show frame in Tkinter
            try:
                img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                img = cv2.resize(img, (600, 350))
                img_data = cv2.imencode('.png', img)[1].tobytes()
                img_tk = tk.PhotoImage(data=img_data)
                self.video_label.imgtk = img_tk
                self.video_label.configure(image=img_tk)
            except Exception as e:
                print('Frame display error:', e, file=sys.stderr)

        return True

    # ----------------------------
    # Periodic update scheduled by Tkinter
    # ----------------------------
    def _periodic_update(self):
        if not self.running:
            return
        self._single_update()
        # schedule next
        self.window.after(int(1000 / self.fps), self._periodic_update)

    # -------- VOSK 音声処理スレッド --------
    def _audio_loop(self):
        print("Start speech recognition thread")
        try:
            while self.running:
                # print("audio_loop")
                try:
                    data = self.audio_q.get(timeout=1.0)
                except queue.Empty:
                    continue

                try:
                    # recognizer 未初期化チェック
                    if self.rec is None:
                        print("[VOSK] recognizer not initialized", file=sys.stderr)
                        continue
                    
                    # Vosk で判定
                    if self.rec.AcceptWaveform(data):
                        res = json.loads(self.rec.Result())
                        text = res.get("text", "")
                        if text:
                            print("[VOSK Final]", text)

                        if "initiative" in text:
                            self.audio_message = "K"
                        
                        if "praxis" in text:
                            self.audio_message = "J"
                        
                        if "symbiose" in text:
                            self.audio_message = "L"
                    else:
                        partial = json.loads(self.rec.PartialResult())
                        p = partial.get("partial", "").lower()
                        
                except Exception as e_inner:
                    print(f"[VOSK inner error]: {e_inner}", file=sys.stderr)

        except Exception as e_outer:
            print(f"[VOSK thread fatal error]: {e_outer}", file=sys.stderr)
        finally:
            print("Exiting speech recognition thread")


    # ----------------------------
    # Stop and cleanup
    # ----------------------------
    def stop(self):
        if not self.running:
            return
        self.running = False

        try:
            self.sd_stream.stop()
        except: pass

        # Close serial
        try:
            if self.ser is not None:
                self.ser.close()
        except:
            pass

        # release capture and destroy window if present
        try:
            if self.cap and self.cap.isOpened():
                self.cap.release()
        except Exception:
            pass
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        if self.view:
            try:
                self.window.quit()
                self.window.destroy()
            except Exception:
                pass

# ----------------------------
# Entry point
# ----------------------------
if __name__ == '__main__':
    # Example: GUI mode
    try:
        # UDPポートを指定 (Unity側と合わせる)
        WalkGUI(model_path='yolov8n-pose.pt', fps=30, pick_frame=8, th=0.85, view=True, udp_port=12345)
    except Exception as e:
        print('Fatal error:', e, file=sys.stderr)
        sys.exit(1)