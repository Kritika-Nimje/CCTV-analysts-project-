# flask_gcs_signed_url.py

from flask import Flask, request, jsonify
from google.cloud import storage
from google.auth.transport.requests import Request
from google.oauth2 import service_account
import datetime
import os

# ---------------- CONFIG ----------------
SERVICE_ACCOUNT_FILE = "gcs-service-account.json"  # path to your downloaded JSON key
BUCKET_NAME = "cctv-motion-clips-kritika-nimje"        # replace with your bucket name
SIGNED_URL_EXPIRATION = 15 * 60  # seconds (15 minutes)

# ---------------- INIT ----------------
app = Flask(__name__)
credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE
)
client = storage.Client(credentials=credentials, project=credentials.project_id)
bucket = client.bucket(BUCKET_NAME)

# ---------------- ROUTES ----------------
@app.route("/get_upload_url", methods=["POST"])
def get_upload_url():
    """
    Expects JSON body with:
    {
        "filename": "Cam2_2025-10-11_14-32-08.mp4"
    }
    Returns a signed URL for direct upload.
    """
    data = request.get_json()
    if "filename" not in data:
        return jsonify({"error": "Missing filename"}), 400

    blob = bucket.blob(data["filename"])

    url = blob.generate_signed_url(
        version="v4",
        expiration=datetime.timedelta(seconds=SIGNED_URL_EXPIRATION),
        method="PUT",
        content_type="video/mp4",
    )

    return jsonify({"signed_url": url, "expires_in": SIGNED_URL_EXPIRATION})

# ---------------- RUN ----------------
if __name__ == "__main__":
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = SERVICE_ACCOUNT_FILE
    app.run(host="0.0.0.0", port=5000, debug=True)
