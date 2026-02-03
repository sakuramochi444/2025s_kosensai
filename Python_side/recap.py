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
    def __init__(self, model_path='yolov8n-pose.pt', fps=10, pick_frame=30, th=0.75, view=True, udp_port=12345):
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

        # --- [UDP送信用タイマー] ---
        self.last_space_send_time = 0.0
        self.walk_signal_interval = 0.5 
        # --- [変更ここまで] ---

        # --- [カメラ初期化] ---
        self.cap_lower = cv2.VideoCapture(0) # 下半身用
        self.cap_upper = cv2.VideoCapture(1) # 上半身・顔用

        if not self.cap_lower.isOpened():
            raise RuntimeError('Cannot open camera 0 (for lower body)')
        if not self.cap_upper.isOpened():
            raise RuntimeError('Cannot open camera 1 (for upper body)')
        # --- [変更ここまで] ---

        # load model (may download if needed)
        self.model = YOLO(model_path)

        # UDPソケットの初期化
        self.udp_ip = "127.0.0.1" # ローカルホスト (同一PC)
        self.udp_port = int(udp_port)
        self.sock = socket.socket(socket.AF_INET, # Internet
                                    socket.SOCK_DGRAM) # UDP
        print(f"UDP送信先: {self.udp_ip}:{self.udp_port}")

        # GUI objects will be created if view True
        if self.view:
            self._init_gui()

        # start main loop in thread to allow clean shutdown
        self.running = True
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
        # --- [ここから変更] ---
        self.window = tk.Tk()
        self.window.title('Walk Analysis GUI (YOLOv8 Pose)')
        self.window.geometry('1600x700') # [変更] ウィンドウサイズを拡大
        self.window.protocol('WM_DELETE_WINDOW', self.stop)

        # video display (カメラ1 上半身)
        tk.Label(self.window, text='Cam 1: Upper Body / Facing').place(x=10, y=10)
        self.video_label_upper = tk.Label(self.window)
        self.video_label_upper.place(x=10, y=30) # (600x350)

        # video display (カメラ0 下半身)
        tk.Label(self.window, text='Cam 0: Lower Body / Walking').place(x=620, y=10)
        self.video_label_lower = tk.Label(self.window) # [追加]
        self.video_label_lower.place(x=620, y=30) # (600x350) [追加]

        # score (コントロール類を右へ移動)
        tk.Label(self.window, text='Walk Score (from Cam 0)').place(x=1250, y=30) # [変更] x=950 -> 1250
        self.score_var = tk.DoubleVar(value=0.0)
        self.score_bar = ttk.Progressbar(self.window, orient='horizontal', length=200, mode='determinate', variable=self.score_var, maximum=1.0)
        self.score_bar.place(x=1250, y=60) # [変更] x=950 -> 1250

        self.status_label = tk.Label(self.window, text='status', font=('Arial', 16))
        self.status_label.place(x=1250, y=120) # [変更] x=950 -> 1250
        self.direction_label = tk.Label(self.window, text='direction', font=('Arial', 16))
        self.direction_label.place(x=1250, y=170) # [変更] x=950 -> 1250

        # plot area (配置位置を変更)
        self.fig, self.ax = plt.subplots(figsize=(6, 2.5)) # [変更] サイズ微調整
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.window)
        self.canvas.get_tk_widget().place(x=10, y=400) # [変更] y=400
        # --- [変更ここまで] ---

    # ----------------------------
    # Single-step update (no GUI scheduling)
    # ----------------------------
    def _single_update(self):
        if not self.running:
            return False

        # --- 1. 下半身処理 (カメラ 0) ---
        ret_lower, frame_lower = self.cap_lower.read()
        if not ret_lower:
            print("Cannot read from camera 0 (Lower)", file=sys.stderr)
            self.stop()
            return False

        try:
            results_lower = self.model(frame_lower, verbose=False)
        except Exception as e:
            print('Model inference error (Lower):', e, file=sys.stderr)
            results_lower = None

        current_walking = False # デフォルト

        if results_lower and len(results_lower) > 0 and hasattr(results_lower[0], 'keypoints') and results_lower[0].keypoints is not None:
            try:
                kpts_lower = results_lower[0].keypoints.data[0].cpu().numpy()
            except Exception:
                kpts_lower = None

            if kpts_lower is not None and kpts_lower.shape[0] >= 17:
                # 下半身キューの更新
                for idx, name in LOWER_BODY_IDX.items():
                    self.lower_lm_queue[name].insert(0, float(kpts_lower[idx][1]))
                    self.lower_lm_queue[name].pop()

                walk = self.analyzer.analyze_walk(self.lower_lm_queue, self.fps)
                current_walking = walk['is_walking']

                # self.result の歩行部分を更新
                self.result.update({
                    'walking': walk['is_walking'],
                    'score': walk['score'],
                    'period': walk['period'],
                    'diff': walk['diff'],
                    'fitted': walk['fitted']
                })
                
                # --- [ここから変更] ---
                # (GUI用に描画する処理を有効化)
                if self.view:
                    for idx in LOWER_BODY_IDX.keys():
                        conf = float(kpts_lower[idx][2])
                        if conf > 0.3:
                            cv2.circle(frame_lower, (int(kpts_lower[idx][0]), int(kpts_lower[idx][1])), 6, (0, 255, 0), -1)
                # --- [変更ここまで] ---


        # --- 2. 上半身処理 (カメラ 1) ---
        ret_upper, frame_upper = self.cap_upper.read()
        if not ret_upper:
            print("Cannot read from camera 1 (Upper)", file=sys.stderr)
            self.stop()
            return False
            
        h_upper, w_upper = frame_upper.shape[:2]

        try:
            results_upper = self.model(frame_upper, verbose=False)
        except Exception as e:
            print('Model inference error (Upper):', e, file=sys.stderr)
            results_upper = None

        current_facing = 'unknown' # デフォルト

        if results_upper and len(results_upper) > 0 and hasattr(results_upper[0], 'keypoints') and results_upper[0].keypoints is not None:
            try:
                kpts_upper = results_upper[0].keypoints.data[0].cpu().numpy()
            except Exception:
                kpts_upper = None

            if kpts_upper is not None and kpts_upper.shape[0] >= 17:
                # 上半身キューの更新
                for idx, name in UPPER_BODY_IDX.items():
                    self.upper_lm_queue[name].insert(0, [float(kpts_upper[idx][0]), float(kpts_upper[idx][1]), float(kpts_upper[idx][2])])
                    self.upper_lm_queue[name].pop()

                facing = self.analyzer.analyze_facing(self.upper_lm_queue, w_upper)
                current_facing = facing

                # self.result の向き部分を更新
                self.result['facing'] = facing
                
                # GUI用に frame_upper に描画
                if self.view:
                    for idx in UPPER_BODY_IDX.keys():
                        conf = float(kpts_upper[idx][2])
                        if conf > 0.3:
                            cv2.circle(frame_upper, (int(kpts_upper[idx][0]), int(kpts_upper[idx][1])), 6, (0, 0, 255), -1)


        # --- 3. UDP送信処理 (両方の結果を使用) ---
        message = ""
        current_time = time.time() # 現在時刻を取得
        
        # 1. 向き (カメラ1の結果)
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
            
        # 2. 歩行 (カメラ0の結果)
        send_space_signal = False
        if current_walking:
            if (current_time - self.last_space_send_time) > self.walk_signal_interval:
                send_space_signal = True
                self.last_space_send_time = current_time 
        
        if send_space_signal:
            message += ",SPACE"
        else:
            message += ",NONE"
            
        # 3. 送信 (UTF-8エンコード)
        try:
            self.sock.sendto(message.encode('utf-8'), (self.udp_ip, self.udp_port))
        except Exception as e:
            print(f"UDP送信エラー: {e}", file=sys.stderr)
        
        
        # --- 4. GUI更新 (両方の映像と結果を使用) ---
        if self.view:
            # update score and direction (結果は self.result から)
            self.score_var.set(self.result['score'])
            self.status_label.config(text=f"Walking (Cam0): {self.result['walking']}  Score: {self.result['score']:.2f}")
            self.direction_label.config(text=f"Facing (Cam1): {self.result['facing']}")

            # update plot (歩行グラフ)
            self.ax.clear()
            if self.result['diff'] is not None:
                self.ax.plot(self.result['diff'], label='diff')
            if self.result['fitted'] is not None:
                self.ax.plot(self.result['fitted'], label='fitted')
            self.ax.legend()
            self.canvas.draw()

            # --- [ここから変更] ---
            # show frame in Tkinter (カメラ1の映像)
            try:
                img_upper = cv2.cvtColor(frame_upper, cv2.COLOR_BGR2RGB) # frame_upper を使用
                img_upper = cv2.resize(img_upper, (600, 350))
                img_data_upper = cv2.imencode('.png', img_upper)[1].tobytes()
                img_tk_upper = tk.PhotoImage(data=img_data_upper)
                self.video_label_upper.imgtk = img_tk_upper
                self.video_label_upper.configure(image=img_tk_upper)
            except Exception as e:
                print('Frame display error (Upper):', e, file=sys.stderr)

            # show frame in Tkinter (カメラ0の映像) [追加]
            try:
                img_lower = cv2.cvtColor(frame_lower, cv2.COLOR_BGR2RGB) # frame_lower を使用
                img_lower = cv2.resize(img_lower, (600, 350))
                img_data_lower = cv2.imencode('.png', img_lower)[1].tobytes()
                img_tk_lower = tk.PhotoImage(data=img_data_lower)
                self.video_label_lower.imgtk = img_tk_lower
                self.video_label_lower.configure(image=img_tk_lower)
            except Exception as e:
                print('Frame display error (Lower):', e, file=sys.stderr)
            # --- [変更ここまで] ---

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

    # ----------------------------
    # Stop and cleanup
    # ----------------------------
    def stop(self):
        if not self.running:
            return
        self.running = False
        
        # 両方のカメラを解放
        try:
            if self.cap_lower and self.cap_lower.isOpened():
                self.cap_lower.release()
        except Exception:
            pass
        try:
            if self.cap_upper and self.cap_upper.isOpened():
                self.cap_upper.release()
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