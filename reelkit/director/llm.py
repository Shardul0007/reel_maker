"""The language model behind the writer and the critic.

Mock by default (hard rule: PROVIDER_MODE=mock). Live only with PROVIDER_MODE=live and a real GEMINI_FREE_API_KEY,
the key of a Google AI Studio project with no billing linked, so the director never costs money. A missing or
placeholder key falls back to the mock (golden rule 7: anyone can run everything without keys).

The key is held privately and never printed, logged or put in an error message.
"""
from __future__ import annotations

import time
from typing import Optional, Sequence, Type

from pydantic import BaseModel, ValidationError

from .. import config

DEFAULT_MODEL = "gemini-3.1-flash-lite"
PLACEHOLDERS = ("your", "placeholder", "xxx", "changeme", "example", "todo", "<", "dummy")


class LLMError(RuntimeError):
    pass


class LLM:
    """generate(task, prompt, schema, images, context) -> an instance of schema.

    task is "writer", "freeform", "critic" or "design". Live models read the prompt and images; the mock reads context instead."""
    mode = "base"
    calls = 0

    def generate(self, task: str, prompt: str, schema: Type[BaseModel], images: Sequence[bytes] = (),
                 context: Optional[dict] = None) -> BaseModel:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"mode": self.mode}


class MockLLM(LLM):
    """Deterministic writer and an approving critic, from the brief alone. seed picks the variation."""
    mode = "mock"

    def __init__(self, seed: int = 0, note: Optional[str] = None):
        self.seed, self.note = seed, note

    def generate(self, task, prompt, schema, images=(), context=None):
        from . import mock
        self.calls += 1
        if task == "writer":
            return mock.write(context["brief"], self.seed + 13 * int(bool(context.get("problems"))), schema)
        if task == "freeform":
            return mock.freeform(context["brief"], self.seed + 13 * int(bool(context.get("problems"))), schema)
        if task == "critic":
            return schema(ok=True, problems=[], hook_strength=3)
        raise ValueError(f"unknown task {task!r}")

    def describe(self) -> dict:
        d = {"mode": self.mode, "seed": self.seed}
        if self.note:
            d["note"] = self.note
        return d


class GeminiLLM(LLM):
    mode = "live"

    def __init__(self, key: str, client=None, model: str = DEFAULT_MODEL, retries: int = 2, wait: float = 10.0):
        self.__key = key                 # name-mangled: not in repr, vars() shows it only as _GeminiLLM__key
        self.model, self.retries, self.wait = model, retries, wait
        self._client = client

    def __repr__(self) -> str:
        return f"GeminiLLM(model={self.model!r})"

    __str__ = __repr__

    def describe(self) -> dict:
        return {"mode": self.mode, "model": self.model}

    @property
    def client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=self.__key)
        return self._client

    def generate(self, task, prompt, schema, images=(), context=None):
        from google.genai import types
        contents = [types.Part.from_bytes(data=b, mime_type="image/jpeg") for b in images] + [prompt]
        cfg = types.GenerateContentConfig(response_mime_type="application/json",
                                          response_json_schema=schema.model_json_schema(),
                                          temperature=1.0 if task == "writer" else 0.2)
        last = ""
        for attempt in range(self.retries + 1):
            try:
                self.calls += 1
                resp = self.client.models.generate_content(model=self.model, contents=contents, config=cfg)
            except Exception as e:                       # the message may echo the request; keep only the code
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                last = f"{type(e).__name__} {code or ''}".strip()
                if code in (429, 500, 503) and attempt < self.retries:
                    time.sleep(self.wait * 2 ** attempt)     # the free tier is rate limited: back off
                    continue
                raise LLMError(f"Gemini {task} call failed: {last}") from None
            try:
                return schema.model_validate_json(resp.text or "")
            except ValidationError as e:
                last = f"answer did not fit the schema ({e.error_count()} errors)"
                if attempt < self.retries:
                    continue
        raise LLMError(f"Gemini {task} call failed: {last}")


def real_key(key: Optional[str]) -> bool:
    k = (key or "").strip()
    return len(k) >= 20 and not any(p in k.lower() for p in PLACEHOLDERS)


def from_env(env: Optional[dict] = None, client=None, seed: int = 0) -> LLM:
    env = config.env() if env is None else env
    mode = (env.get("PROVIDER_MODE") or "mock").strip().lower()
    if mode != "live":
        return MockLLM(seed)
    key = env.get("GEMINI_FREE_API_KEY")
    if not real_key(key):
        return MockLLM(seed, note="PROVIDER_MODE=live but GEMINI_FREE_API_KEY is missing or a placeholder: mock used")
    return GeminiLLM(key, client=client, model=env.get("REELKIT_GEMINI_MODEL") or DEFAULT_MODEL)
