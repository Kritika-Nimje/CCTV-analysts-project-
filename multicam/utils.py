from datetime import datetime

def now_ts():
    """Return a timestamp string for filenames (milliseconds precision)."""
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
