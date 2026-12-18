"""Settings, all from environment variables so the NAS and my PC can differ."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.environ.get("BJJ_DATA", ROOT / "data"))
# somewhere the app can write: thumbnails, saved clips, tags and plans
STATE_DIR = Path(os.environ.get("BJJ_STATE", ROOT / "state"))
# where the videos live, so a clip can be played. the index stores paths relative to this
VIDEO_ROOT = Path(os.environ.get("BJJ_VIDEOS", r"M:\bjj"))
# sites allowed to call the API from a browser, comma separated
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "BJJ_ORIGINS", "https://www.taylordorsett.com,https://taylordorsett.com").split(",") if o.strip()]

# the model that answers. anything with an OpenAI style API works, like OpenAI, Groq or Ollama
LLM_BASE_URL = os.environ.get("BJJ_LLM_URL", "https://api.openai.com/v1")
LLM_MODEL = os.environ.get("BJJ_LLM_MODEL", "gpt-4.1-mini")
LLM_API_KEY = os.environ.get("BJJ_LLM_KEY") or os.environ.get("OPENAI_API_KEY", "none")
# extra request fields as JSON, like {"reasoning_effort": "none"} for a local model
LLM_EXTRA = json.loads(os.environ.get("BJJ_LLM_EXTRA", "{}"))
# writing voice notes out as text. it goes to the same service as the coach, and only when I say yes
TRANSCRIBE_MODEL = os.environ.get("BJJ_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe")

# the scrypt hash of the one password, made with: python -m app.auth
PASSWORD_HASH = os.environ.get("BJJ_PASSWORD_HASH", "")
# signs login tokens. set it so a restart doesnt log everyone out
SECRET = os.environ.get("BJJ_SECRET", "")
# only for trying it on my own PC. the server wont start without a password otherwise
NO_LOGIN = os.environ.get("BJJ_NO_LOGIN") == "1"
# behind a proxy like Tailscale the real address is in X-Forwarded-For
TRUST_PROXY = os.environ.get("BJJ_TRUST_PROXY") == "1"
