import os
import cv2
import signal
import threading

# ---------------- CONFIG ----------------
# List of RTSP cameras to monitor
RTSP_STREAMS = [
    ("Cam2", "rtsp://admin:admin123@192.168.1.240:554/cam/realmonitor?channel=2&subtype=0"),
    ("Cam1", "rtsp://admin:admin123@192.168.1.240:554/cam/realmonitor?channel=1&subtype=0"),
    ("Cam3", "rtsp://admin:admin123@192.168.1.240:554/cam/realmonitor?channel=3&subtype=0"),
]

# ---------------- MOTION & RECORDING SETTINGS ----------------
RESIZE_WIDTH = 480            # Resize width for processing (0 = keep original)
MOTION_THRESHOLD = 600        # Number of moving pixels needed to trigger motion
RECONNECT_DELAY = 4           # Seconds to wait before retrying RTSP connection
SAVE_ROOT = "motion_clips"    # Directory to save recorded clips
SHOW_WINDOWS = True           # Show live camera previews
USE_TCP = True                # Use TCP for RTSP (more stable)
NO_MOTION_DELAY = 3           # Stop recording if no motion for this many seconds
FPS = 20                      # Recording framerate
# URL of your Flask GCS signed URL backend
FLASK_BACKEND_URL = "http://192.168.1.33:5000"


# ---------------- SYSTEM BEHAVIOR ----------------
# Limit CPU threading for OpenCV and BLAS libs (improves stability)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
cv2.setNumThreads(0)

# Global stop event (used by all threads)
stop_event = threading.Event()

def graceful_exit(*_):
    """Allow Ctrl+C to cleanly stop all threads."""
    stop_event.set()

signal.signal(signal.SIGINT, graceful_exit)
if os.name == "nt":  # Windows-specific handling
    try:
        signal.signal(signal.SIGTERM, graceful_exit)
    except Exception:
        pass

# Ensure clip directory exists
os.makedirs(SAVE_ROOT, exist_ok=True)
