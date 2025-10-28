import threading
import queue
import os
import requests
import time

# Global queue shared with CameraWorker
UPLOAD_QUEUE = queue.Queue()


def uploader_worker():
    """
    Worker that continuously uploads video clips from UPLOAD_QUEUE
    using the signed URL obtained from Flask backend.
    """
    while True:
        item = UPLOAD_QUEUE.get()
        if item is None:  # Shutdown signal
            break

        filepath, cam_name, flask_url = item
        filename = os.path.basename(filepath)

        try:
            if not os.path.exists(filepath):
                print(f"⚠️ [{cam_name}] File not found for upload: {filepath}")
                UPLOAD_QUEUE.task_done()
                continue

            file_size = os.path.getsize(filepath)
            if file_size < 1024:
                print(f"🗑️ [{cam_name}] Skipping tiny/empty file ({file_size} bytes).")
                os.remove(filepath)
                UPLOAD_QUEUE.task_done()
                continue

            # Get signed URL from Flask backend
            resp = requests.post(
                f"{flask_url}/get_upload_url",
                json={"filename": filename},
                timeout=10
            )
            if resp.status_code != 200:
                print(f"❌ [{cam_name}] Failed to get signed URL: {resp.text}")
                UPLOAD_QUEUE.task_done()
                continue

            signed_url = resp.json().get("signed_url")
            if not signed_url:
                print(f"❌ [{cam_name}] No signed URL in backend response.")
                UPLOAD_QUEUE.task_done()
                continue

            # Upload file via signed URL (streamed upload)
            print(f"⬆️  [{cam_name}] Uploading {filename} ({file_size / 1024:.1f} KB)...")
            with open(filepath, "rb") as f:
                r = requests.put(
                    signed_url,
                    data=f,  # Stream the file instead of reading all at once
                    headers={"Content-Type": "video/mp4"},
                    timeout=60
                )

            # Check upload result
            if r.status_code in [200, 201]:
                print(f"✅ [{cam_name}] Uploaded {filename} to GCS successfully!")
                try:
                    os.remove(filepath)
                except Exception as e:
                    print(f"⚠️ [{cam_name}] Could not delete local file: {e}")
            else:
                print(f"❌ [{cam_name}] Upload failed ({r.status_code}): {r.text[:200]}")

        except requests.exceptions.Timeout:
            print(f"⚠️ [{cam_name}] Upload timed out for {filename}. Retrying later.")
            # Retry by putting back into queue
            UPLOAD_QUEUE.put((filepath, cam_name, flask_url))
            time.sleep(5)

        except Exception as e:
            print(f"❌ [{cam_name}] Exception during upload: {e}")

        finally:
            UPLOAD_QUEUE.task_done()


# Start uploader thread as daemon
_upload_thread = threading.Thread(target=uploader_worker, daemon=True)
_upload_thread.start()
