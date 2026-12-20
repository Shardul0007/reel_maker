"""The only place the app touches Gemini: the text director, and one model listing at startup.

Keys are read from the environment here on the server. They are never logged or sent to the browser.
"""
from __future__ import annotations

import os
import threading

from .store import ROOT

ENV_NAMES = ("GEMINI_FREE_KEY", "GEMINI_TEXT_MODEL")
_models = {"state": "unchecked", "message": ""}


def load_env(path=ROOT / ".env"):
    """Take only the two names the app uses from .env; anything else in there is ignored."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, eq, value = line.strip().partition("=")
            if eq and name.strip() in ENV_NAMES:
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def key() -> str:
    return os.environ.get("GEMINI_FREE_KEY", "")


def model() -> str:
    return os.environ.get("GEMINI_TEXT_MODEL", "")


def status() -> dict:
    """What to tell the person about the director. Never includes the key."""
    if not key():
        return {"ready": False, "state": "no_key", "model": model(), "message":
                "GEMINI_FREE_KEY is not set, so the director cannot be asked. Add it to .env and restart, "
                "or load a storyboard JSON instead."}
    if not model():
        return {"ready": False, "state": "no_model", "model": "", "message":
                "GEMINI_TEXT_MODEL is not set. Add a Gemini text model name to .env and restart, "
                "or load a storyboard JSON instead."}
    return {"ready": True, "model": model(), **_models}


def explain(err: Exception) -> str:
    code = getattr(err, "code", None)
    name = type(err).__name__
    if code == 404:
        return f"Gemini does not know the model '{model()}'. Check GEMINI_TEXT_MODEL in .env."
    if code in (401, 403) or (code == 400 and "api key" in str(err).lower()):
        return "Gemini refused the key. Check GEMINI_FREE_KEY in .env."
    if code == 429:
        return "The free Gemini quota is used up for now. Wait a little and try again."
    if isinstance(code, int) and code >= 500:
        return f"Gemini is having trouble right now (error {code}). Try again in a minute."
    if "Timeout" in name or code == 408:
        return "Gemini took too long to answer. Try again."
    if "Connect" in name or "Network" in name:
        return "Could not reach Gemini. Check the internet connection."
    text = str(err)
    return f"The director failed: {text.replace(key(), '[key]') if key() else text}"[:400]


def check_models():
    """List the models once and note whether GEMINI_TEXT_MODEL is one of them."""
    if not status()["ready"]:
        return
    _models.update(state="checking", message=f"Checking that Gemini has the model '{model()}'...")

    def run():
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=key(), http_options=types.HttpOptions(timeout=20_000))
            names = {m.name.removeprefix("models/") for m in client.models.list()}
        except Exception as e:  # noqa: BLE001 - shown on screen
            _models.update(state="error", message=f"Could not check the model name. {explain(e)}")
            return
        if model().removeprefix("models/") in names:
            _models.update(state="ok", message=f"Director model: {model()} (available).")
        else:
            near = sorted(n for n in names if n.startswith("gemini") and "flash" in n and "image" not in n)[:8]
            _models.update(state="missing", message=f"Gemini has no model called '{model()}'. Set GEMINI_TEXT_MODEL "
                           f"in .env to one that exists, for example: {', '.join(near) or 'see AI Studio'}.")
    threading.Thread(target=run, daemon=True, name="model-check").start()
