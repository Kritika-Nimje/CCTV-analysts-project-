import os
import cv2
import time
import threading
from collections import deque
from .config import (
    USE_TCP, RECONNECT_DELAY, SHOW_WINDOWS,
    RESIZE_WIDTH, MOTION_THRESHOLD, stop_event, FLASK_BACKEND_URL
)
from .utils import now_ts
from multicam.upload_queue import UPLOAD_QUEUE  # global upload queue


class CameraWorker(threading.Thread):
    """
    Multi-camera friendly Camera Worker:
      - Detects motion
      - Records video locally
      - Uploads clips to GCS via upload queue
    """

    def __init__(self, cam_name, rtsp_url):
        super().__init__(daemon=True)
        self.cam_name = cam_name
        self.rtsp_url = rtsp_url

        # Motion detection setup
        self.fgbg = cv2.createBackgroundSubtractorMOG2(
            history=400, varThreshold=50, detectShadows=True
        )
        self.morph_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))

        # Video handling
        self.cap = None
        self.video_writer = None
        self.recording = False
        self.last_motion_time = 0
        self.save_dir = os.path.join("temp_clips", self.cam_name)
        os.makedirs(self.save_dir, exist_ok=True)

        self.preview = None
        self.recent_frames = deque(maxlen=30)
        self.NO_MOTION_DELAY = 3  # seconds
        self.frame_count = 0

    # ---------- STREAM ----------
    def open_stream(self):
        if USE_TCP:
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
        self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        try:
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        if not self.cap or not self.cap.isOpened():
            print(f"❌ [{self.cam_name}] Cannot open RTSP stream.")
            return False
        print(f"✅ [{self.cam_name}] RTSP stream opened successfully.")
        return True

    # ---------- MOTION DETECTION ----------
    def detect_motion(self, frame):
        if frame is None or frame.size == 0:
            return False
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        fgmask = self.fgbg.apply(gray)
        fgmask = cv2.morphologyEx(fgmask, cv2.MORPH_OPEN, self.morph_kernel)
        _, thresh = cv2.threshold(fgmask, 200, 255, cv2.THRESH_BINARY)
        motion_pixels = cv2.countNonZero(thresh)
        return motion_pixels > MOTION_THRESHOLD

    # ---------- RECORDING ----------
    def start_recording(self, frame):
        if frame is None or frame.size == 0:
            print(f"⚠️ [{self.cam_name}] Ignoring empty frame on record start.")
            return

        h, w = frame.shape[:2]
        frame_size = (int(w), int(h))
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        timestamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        self.current_filename = os.path.join(
            self.save_dir, f"{self.cam_name}_{timestamp}.mp4"
        )

        self.video_writer = cv2.VideoWriter(
            self.current_filename, fourcc, 20.0, frame_size, True
        )
        self.recording = True
        self.frame_count = 0
        print(f"🎬 [{self.cam_name}] Recording started — {self.current_filename} ({frame_size})")

        # Write buffered frames
        while self.recent_frames:
            f = self.recent_frames.popleft()
            if f is not None and f.size > 0:
                self.video_writer.write(f)
                self.frame_count += 1

    def stop_recording(self):
        if not self.recording:
            return

        if self.video_writer:
            self.video_writer.release()
            self.video_writer = None

        self.recording = False
        print(f"💾 [{self.cam_name}] Recording stopped. Frames written: {self.frame_count}")

        # Wait briefly to ensure MP4 file is finalized
        time.sleep(0.5)

        # Validate file integrity
        if not os.path.exists(self.current_filename):
            print(f"⚠️ [{self.cam_name}] File missing after stop — skipping upload.")
            return

        file_size = os.path.getsize(self.current_filename)
        if self.frame_count < 5 or file_size < 1024:
            print(f"🗑️ [{self.cam_name}] Invalid or empty clip ({file_size} bytes) — deleting.")
            try:
                os.remove(self.current_filename)
            except Exception:
                pass
            return

        # Queue for upload
        print(f"📤 [{self.cam_name}] Added clip to upload queue ({file_size/1024:.1f} KB).")
        UPLOAD_QUEUE.put((self.current_filename, self.cam_name, FLASK_BACKEND_URL))

    # ---------- MAIN LOOP ----------
    def run(self):
        prev_time = 0.0
        fps_ema = 0.0

        while not stop_event.is_set():
            if self.cap is None or not self.cap.isOpened():
                if not self.open_stream():
                    if stop_event.wait(RECONNECT_DELAY):
                        break
                    continue

            ok, frame = self.cap.read()
            if not ok or frame is None or frame.size == 0:
                print(f"⚠️ [{self.cam_name}] Frame grab failed. Reconnecting...")
                try:
                    self.cap.release()
                except Exception:
                    pass
                self.cap = None
                if stop_event.wait(RECONNECT_DELAY):
                    break
                continue

            # Resize frame if needed
            if RESIZE_WIDTH and frame.shape[1] != RESIZE_WIDTH:
                scale = RESIZE_WIDTH / float(frame.shape[1])
                frame = cv2.resize(frame, (RESIZE_WIDTH, int(frame.shape[0] * scale)))

            self.recent_frames.append(frame.copy())

            # Motion detection
            motion_detected = self.detect_motion(frame)
            if motion_detected:
                self.last_motion_time = time.time()
                if not self.recording:
                    self.start_recording(frame)
            else:
                if self.recording and (time.time() - self.last_motion_time > self.NO_MOTION_DELAY):
                    self.stop_recording()

            if self.recording and self.video_writer:
                if frame is not None and frame.size > 0:
                    self.video_writer.write(frame)
                    self.frame_count += 1

            # Overlay for display
            annotated = frame.copy()
            status = "Motion" if motion_detected else "No Motion"
            color = (0, 0, 255) if motion_detected else (180, 180, 180)
            cv2.putText(annotated, status, (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)

            now = time.time()
            fps = 1.0 / (now - prev_time) if prev_time else 0.0
            prev_time = now
            fps_ema = 0.85 * fps_ema + 0.15 * fps if fps_ema else fps
            cv2.putText(annotated, f"{self.cam_name} | FPS: {fps_ema:.1f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

            self.preview = annotated
            if SHOW_WINDOWS:
                cv2.imshow(self.cam_name, annotated)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    stop_event.set()
                    break

        # Cleanup
        if self.recording:
            self.stop_recording()
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
        if SHOW_WINDOWS:
            try:
                cv2.destroyWindow(self.cam_name)
            except Exception:
                pass
