import os
import secrets
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'payguard.db'}")
JWT_SECRET = os.getenv("PAYGUARD_SECRET") or secrets.token_urlsafe(48)
DEMO_MODE = os.getenv("PAYGUARD_DEMO", "0") == "1"
SECURE_COOKIE = os.getenv("PAYGUARD_SECURE_COOKIE", "0") == "1"
ORIGINS = os.getenv("PAYGUARD_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(",")
MAX_FILE_BYTES = int(os.getenv("PAYGUARD_MAX_FILE_BYTES", str(12 * 1024 * 1024)))
MAX_ROWS = int(os.getenv("PAYGUARD_MAX_ROWS", "10000"))
BROKER = os.getenv("PAYGUARD_BROKER", "")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "")
MODEL_STORE = os.getenv("PAYGUARD_MODEL_STORE", "")
_ollama = urlparse(OLLAMA_URL)
if (
    _ollama.scheme != "http"
    or _ollama.hostname not in {"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"}
    or _ollama.username
    or _ollama.path
):
    raise RuntimeError("OLLAMA_URL must identify a trusted local Ollama service")
