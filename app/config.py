"""Settings, all from environment variables so the NAS and my PC can differ."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.environ.get("BJJ_DATA", ROOT / "data"))
# where the videos live, so a clip can be played. the index stores paths relative to this
VIDEO_ROOT = Path(os.environ.get("BJJ_VIDEOS", r"M:\bjj"))
# sites allowed to call the API from a browser, comma separated
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "BJJ_ORIGINS", "https://www.taylordorsett.com,https://taylordorsett.com").split(",") if o.strip()]
