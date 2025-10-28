import time
import sys
import cv2
from .config import *
from .camera_worker import CameraWorker


def main():
    """Main entry point: launch a motion detector per camera."""
    if not RTSP_STREAMS:
        print("⚠️ No RTSP streams configured.")
        sys.exit(1)

    print("🚀 Starting Motion Detection System...")
    workers = []

    # Launch one worker per camera
    for cam_name, url in RTSP_STREAMS:
        w = CameraWorker(cam_name, url)
        w.start()
        workers.append(w)
        print(f"🎥 Started worker for {cam_name}")

    # Main loop to keep process alive and monitor for exit
    try:
        while not stop_event.is_set():
            # Allow 'q' key to quit if showing preview windows
            if SHOW_WINDOWS and (cv2.waitKey(10) & 0xFF) == ord('q'):
                stop_event.set()
                break
            time.sleep(0.05)
    finally:
        print("🛑 Stopping all camera workers...")
        stop_event.set()
        for w in workers:
            w.join(timeout=3.0)
        if SHOW_WINDOWS:
            cv2.destroyAllWindows()
        print("✅ All workers stopped cleanly.")


if __name__ == "__main__":
    main()
