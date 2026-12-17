from __future__ import annotations
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("ASSISTANT_DATA_DIR", ROOT / "data")).expanduser()
DB_PATH = Path(os.getenv("ASSISTANT_DB", ROOT / "assistant.db")).expanduser()
HOST = os.getenv("ASSISTANT_HOST", "127.0.0.1")
if HOST not in {"127.0.0.1", "localhost", "::1"}:
    raise RuntimeError("ASSISTANT_HOST must be a loopback address; Python API is private.")
PORT = int(os.getenv("ASSISTANT_PORT", "8765"))
INTERNAL_API_TOKEN = os.getenv("INTERNAL_API_TOKEN", "")
MODEL_URL = os.getenv("MODEL_URL", "http://127.0.0.1:18080/v1/chat/completions")
MODEL_NAME = os.getenv("MODEL_NAME", "qwen-local")
MODEL_TIMEOUT = float(os.getenv("MODEL_TIMEOUT", "180"))
MODEL_MAX_TOKENS = int(os.getenv("MODEL_MAX_TOKENS", "96"))
SYSTEM_PROMPT_PATH = Path(os.getenv("SYSTEM_PROMPT_PATH", ROOT / "config/system_prompt.md"))
BRIDGE_TOKEN = os.getenv("BRIDGE_TOKEN", "")
MAX_MESSAGE_CHARS = int(os.getenv("MAX_MESSAGE_CHARS", "12000"))
MAX_CONTEXT_CHARS = int(os.getenv("MAX_CONTEXT_CHARS", "5000"))
