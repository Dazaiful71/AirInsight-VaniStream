"""
gemini_client.py - the only module that talks to the Gemini API.

Built on the supported Google Gen AI SDK (`pip install google-genai`); the older
`google-generativeai` package is deprecated. rag_engine and ai_health call these
three functions, so the SDK can change without touching retrieval or health code,
and tests replace `generate` / `get_model` instead of faking SDK internals.
"""
from __future__ import annotations

import threading
from typing import Optional

import config

_lock = threading.Lock()
_clients: dict[tuple[str, float], object] = {}


def sdk_available() -> bool:
    try:
        from google import genai  # noqa: F401
        return True
    except ImportError:
        return False


def _client(timeout: float):
    """One client per (key, timeout). The SDK takes the timeout in milliseconds; retries are off so a
    quota error or a stuck model returns at once and the caller can move on to the next model."""
    from google import genai
    from google.genai import types
    key = (config.GEMINI_API_KEY, float(timeout))
    with _lock:
        if key not in _clients:
            opts = {"timeout": int(timeout * 1000)}
            if hasattr(types, "HttpRetryOptions"):
                opts["retry_options"] = types.HttpRetryOptions(attempts=1)
            _clients[key] = genai.Client(api_key=config.GEMINI_API_KEY, http_options=types.HttpOptions(**opts))
        return _clients[key]


def get_model(name: str, timeout: float = 20.0) -> None:
    """Metadata lookup for one model (no generation quota spent). Raises if the key or model is bad."""
    _client(timeout).models.get(model=name)


def generate(model: str, contents, system: Optional[str] = None, temperature: float = 0.2,
             max_output_tokens: Optional[int] = None, timeout: float = 40.0) -> str:
    """Generate text. `contents` is a prompt string or a list of {"role": "user"|"model", "text": str}.
    Returns the stripped text ("" when the model returns none); raises the SDK's error on failure."""
    from google.genai import types
    if isinstance(contents, str):
        msgs = contents
    else:
        msgs = [types.Content(role="model" if m["role"] in ("model", "assistant") else "user",
                              parts=[types.Part(text=m["text"])]) for m in contents]
    cfg = {"temperature": temperature}
    if max_output_tokens:
        cfg["max_output_tokens"] = int(max_output_tokens)
    if system:
        cfg["system_instruction"] = system
    resp = _client(timeout).models.generate_content(
        model=model, contents=msgs, config=types.GenerateContentConfig(**cfg))
    return (resp.text or "").strip()
