import cv2
import requests
import tempfile

# Replace with your actual GCS public or signed URL:
VIDEO_URL = "https://storage.cloud.google.com/cctv-motion-clips-kritika-nimje/Cam1_2025-10-12_08-25-44.mp4"


def verify_gcs_video(url):
    print(f"🎥 Downloading video from: {url}")

    try:
        # Download video to a temporary local file
        resp = requests.get(url, stream=True, timeout=30)
        resp.raise_for_status()

        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
            for chunk in resp.iter_content(chunk_size=8192):
                tmp.write(chunk)
            temp_path = tmp.name

        print(f"✅ Downloaded to temp file: {temp_path}")

        # Try to open with OpenCV
        cap = cv2.VideoCapture(temp_path)
        if not cap.isOpened():
            print("❌ Failed to open the downloaded video with OpenCV.")
            return

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        print(f"Video info:")
        print(f"  ➤ Frames: {total_frames}")
        print(f"  ➤ FPS: {fps:.2f}")
        print(f"  ➤ Resolution: {width}x{height}")

        # Try reading a few frames
        read_count = 0
        while read_count < 10:
            ret, frame = cap.read()
            if not ret:
                break
            read_count += 1

        cap.release()
        print(f"✅ Successfully read {read_count} frames from the video.")

        if total_frames == 0 or read_count == 0:
            print("⚠️ The file may be empty or corrupted.")
        else:
            print("✅ The uploaded video file is valid and contains frames.")

    except Exception as e:
        print(f"❌ Exception while verifying video: {e}")


if __name__ == "__main__":
    verify_gcs_video(VIDEO_URL)
