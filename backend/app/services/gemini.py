"""One shared Gemini client for embeddings and chat. The API key never leaves the server."""

import threading

from app.core.config import settings

_client = None
_lock = threading.Lock()


class AINotConfiguredError(Exception):
    pass


def get_gemini_client():
    global _client
    if not settings.GEMINI_API_KEY:
        raise AINotConfiguredError("GEMINI_API_KEY is not configured on the server.")
    with _lock:
        if _client is None:
            from google import genai
            from google.genai import types

            _client = genai.Client(
                api_key=settings.GEMINI_API_KEY,
                http_options=types.HttpOptions(timeout=settings.AI_TIMEOUT_SECONDS * 1000),  # milliseconds
            )
    return _client
