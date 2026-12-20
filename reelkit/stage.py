"""Staging: Nano Banana turns the owner's product photo into the shots a template needs (worn, on a surface, the
before and after, three looks). The only step that costs money, so it is fenced in:

    PROVIDER_MODE=live AND ALLOW_PAID_CALLS=true AND a real GEMINI_API_KEY (the paid key), or it is mock
    NB_MAX_IMAGES_PER_RUN  (default 6)   paid images one Stager may make
    NB_MAX_IMAGES_PER_DAY  (default 30)  paid images in a calendar day, kept in a ledger in the cache folder
    GEMINI_IMAGE_MODEL     (default gemini-nano-banana-3)
    USD_TO_INR             (default 92)

A cap is taken before the call and kept if the call fails (it may have been billed). Every image is cached by a hash
of photo + prompt + model, so the same request never pays twice, in this run or a later one.

Mock mode answers from a library of images made earlier (samples/mock_stage.json: role -> file), free.

Hand-made mode (frames_dir; ported from the partner's app, 20 Dec 2026): the owner makes each picture herself in the
Gemini app from the prompt in shot_list() and saves it as <frames_dir>/<role>.png (or .jpg/.jpeg/.webp). Nothing is
paid and nothing is cached: a new upload replaces the old one. A missing picture gets a stand-in from the mock library
so the story can be previewed, and is flagged: the reel is not finished until every picture is there.

The product's design must stay the same in a staged picture. Colour statistics cannot tell a plain beige blouse
from the maroon zari one in these photos (measured: skin, cream and gold are in all of them), so the check is a look:
a free Gemini call shows the owner's photo and the staged one and asks whether the design changed. One retry if it
did; then the image is flagged. In mock mode nothing is checked, and the result says so.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from . import config, paths
from .director.critic import thumbnail
from .director.llm import LLM, real_key
from .templates import PERSON_ROLES, TEMPLATES

DEFAULT_MODEL = "gemini-nano-banana-3"
NB_IMAGE_USD = 0.0336                   # one 1K output image (1,120 tokens at $30/M), Google pricing 17 Dec 2026
NB_INPUT_USD_PER_TOKEN = 1.50e-6
NB_THINKING_USD_PER_TOKEN = 7.50e-6
STAGE_ROLES = PERSON_ROLES | {"surface"}    # the product role uses the owner's own photo, cut out: never generated
ROOT = Path(__file__).resolve().parents[1]

KEEP = ("Use the product in the photo: {product}. Keep it exactly the same: the same item, cut, colours, pattern "
        "and embroidery. Do not redesign it, add to it or remove anything from it. ")
LOOK = "Photorealistic, natural warm light, vertical 9:16 frame, no text, no logos, no watermark."
PROMPTS = {
    "worn": KEEP + "Show a young Indian woman wearing it, a three-quarter portrait in a warm boutique{in_area}; the "
                   "product fully visible, her face natural. " + LOOK,
    "surface": KEEP + "Lay it flat on a polished wooden table in a boutique, a close-up from above so the work is "
                      "clearly visible. " + LOOK,
    "before": "Show a young Indian woman at home looking unhappy, holding up a plain old blouse with no work on it. "
              "The product in the photo must not appear; it only sets the colours of the room. " + LOOK,
    "after": KEEP + "Show a young Indian woman wearing it at a festive party{theme_at}, smiling, friends softly "
                    "blurred behind her. " + LOOK,
    "look1": KEEP + "Show a young Indian woman wearing it, styled for a festive day at home, full length. " + LOOK,
    "look2": KEEP + "Show a young Indian woman wearing it, styled for a wedding, full length. " + LOOK,
    "look3": KEEP + "Show a young Indian woman wearing it, styled for an evening party, full length. " + LOOK,
}
ABOUT = {           # what the writer is told each staged picture shows (its words match the casting rules)
    "worn": "a woman wearing the {product}, three-quarter portrait",
    "surface": "the {product} laid flat on a table, close-up detail",
    "before": "a woman unhappy with a plain old blouse, before",
    "after": "the same woman wearing the {product}, happy at a party",
    "look1": "a woman wearing the {product}, festive look, full length",
    "look2": "a woman wearing the {product}, wedding look, full length",
    "look3": "a woman wearing the {product}, party look, full length",
}


class CapReached(RuntimeError):
    """A paid image was refused before the call: the run or day cap is used up."""


class StageError(RuntimeError):
    """The image call failed or gave no image."""


class DesignVerdict(BaseModel):
    same: bool = Field(description="true if the product in picture 2 has the same design as in picture 1")
    differences: list[str] = Field(default_factory=list, max_length=5,
                                   description="what changed: colour, cut, neckline, sleeves, pattern, embroidery")


def roles_to_stage(template: str) -> list[str]:
    """The pictures a template needs made. Free-form ("F") reels ask for theirs shot by shot (custom prompts)."""
    if template == "F":
        return []
    return [r for r in TEMPLATES[template].roles if r in STAGE_ROLES]


def custom_prompt(what: str, product: str) -> str:
    """A free-form shot's new picture: the director's words, between the same keep-the-design rules."""
    return KEEP.format(product=product) + what.strip() + " " + LOOK


def prompt_for(role: str, product: str, area: Optional[str] = None, theme: Optional[str] = None,
               fix: Optional[list[str]] = None) -> str:
    p = PROMPTS[role].format(product=product, in_area=f" in {area.split(',')[0]}" if area else "",
                             theme_at=f" for {theme}" if theme else "")
    if fix:
        p += " The last picture changed the design (" + "; ".join(fix) + "): keep it identical to the photo."
    return p


def about_for(role: str, product: str) -> str:
    return ABOUT[role].format(product=product)


FRAME_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def shot_list(template: str, photo: Path, product: str, area: Optional[str] = None,
              theme: Optional[str] = None) -> list[dict]:
    """What to make by hand for a template: per picture, its role, the prompt to paste in the Gemini app, the photo to
    attach with it and the file name to save it as."""
    return [{"role": r, "prompt": prompt_for(r, product, area, theme), "attach": Path(photo).name,
             "file": f"{r}.png", "about": about_for(r, product)} for r in roles_to_stage(template)]


class ManualFrames:
    """Pictures the owner made by hand and uploaded."""
    mode = "manual"
    model = "hand-made"

    def __init__(self, frames_dir: Path):
        self.dir = Path(frames_dir)

    def find(self, role: str) -> Optional[Path]:
        for ext in FRAME_EXTS:
            p = self.dir / f"{role}{ext}"
            if p.exists():
                return p
        return None

    def describe(self) -> dict:
        return {"mode": self.mode, "model": self.model, "frames_dir": str(self.dir)}


class MockImages:
    """Answers from images made earlier: samples/mock_stage.json maps a role to a file. Free, no network."""
    mode = "mock"

    def __init__(self, model: str = DEFAULT_MODEL, library: Optional[Path] = None):
        self.model = model
        self.library = Path(library or os.environ.get("REELKIT_MOCK_IMAGES") or ROOT / "samples" / "mock_stage.json")
        self.map = json.loads(self.library.read_text(encoding="utf-8"))

    def pick(self, role: str, prompt: str = "") -> Path:
        """The library picture for a role; for a free-form shot, by what its prompt asks for."""
        if role not in self.map:
            low = prompt.lower()
            role = ("worn" if any(w in low for w in ("wearing", "woman", "bride", "girl", "model")) else
                    "surface" if any(w in low for w in ("table", "flat", "laid", "close")) else "worn")
        return self.library.parent / self.map[role]

    def make(self, role: str, photo: bytes, prompt: str) -> tuple[bytes, float]:
        return self.pick(role, prompt).read_bytes(), 0.0

    def describe(self) -> dict:
        return {"mode": self.mode, "model": self.model, "library": str(self.library)}


class NanoBanana:
    """The paid image model through google-genai: the photo, then the prompt; one portrait image back."""
    mode = "live"

    def __init__(self, key: str, client=None, model: str = DEFAULT_MODEL, usd_to_inr: float = 92.0):
        self.__key = key                       # name-mangled, never in repr
        self._client, self.model, self.rate = client, model, usd_to_inr

    def __repr__(self) -> str:
        return f"NanoBanana(model={self.model!r})"

    def describe(self) -> dict:
        return {"mode": self.mode, "model": self.model}

    def client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=self.__key)
        return self._client

    def make(self, role: str, photo: bytes, prompt: str) -> tuple[bytes, float]:
        from google.genai import types
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE"],
                                          image_config=types.ImageConfig(aspect_ratio="9:16"))
        contents = [types.Part.from_bytes(data=photo, mime_type="image/png"), prompt]
        try:
            resp = self.client().models.generate_content(model=self.model, contents=contents, config=cfg)
        except Exception as e:                 # never pass the provider's message on: keep keys and URLs out of logs
            raise StageError(f"Nano Banana call failed ({type(e).__name__})") from None
        data = None
        for cand in getattr(resp, "candidates", None) or []:
            for part in getattr(getattr(cand, "content", None), "parts", None) or []:
                inline = getattr(part, "inline_data", None)
                if inline is not None and getattr(inline, "data", None):
                    data = inline.data
                    break
            if data:
                break
        if not data:
            raise StageError("Nano Banana gave no image")
        u = getattr(resp, "usage_metadata", None)
        usd = NB_IMAGE_USD
        if u is not None:
            usd += (getattr(u, "prompt_token_count", 0) or 0) * NB_INPUT_USD_PER_TOKEN
            usd += (getattr(u, "thoughts_token_count", 0) or 0) * NB_THINKING_USD_PER_TOKEN
        return data, round(usd * self.rate, 2)


@dataclass
class Staged:
    role: str
    path: Path
    about: str
    cached: bool
    row: dict                              # the cost row for this image
    check: str = "not checked"             # "same", "different: ...", "not checked (mock)", "not needed"
    extra_rows: list[dict] = field(default_factory=list)   # design-check calls and retries
    stand_in: bool = False                 # hand-made mode: the picture is missing, a stand-in fills its place


class Stager:
    def __init__(self, provider, cache_dir: Path, run_cap: int = 6, day_cap: int = 30, llm: Optional[LLM] = None,
                 note: str = ""):
        self.provider, self.llm, self.note = provider, llm, note
        self.dir = Path(cache_dir) / "staged"
        self.ledger = Path(cache_dir) / "nanobanana-days.json"
        self.run_cap, self.day_cap = run_cap, day_cap
        self.paid_calls = 0

    def __repr__(self) -> str:
        return f"Stager({self.provider!r}, run_cap={self.run_cap}, day_cap={self.day_cap})"

    def _reserve(self) -> None:
        """Take one paid image from both caps, before the call."""
        if self.paid_calls >= self.run_cap:
            raise CapReached(f"Nano Banana cap reached: {self.run_cap} images per run (NB_MAX_IMAGES_PER_RUN)")
        today = datetime.date.today().isoformat()
        days = json.loads(self.ledger.read_text(encoding="utf-8")) if self.ledger.exists() else {}
        if days.get(today, 0) >= self.day_cap:
            raise CapReached(f"Nano Banana cap reached: {self.day_cap} images per day (NB_MAX_IMAGES_PER_DAY)")
        days = {today: days.get(today, 0) + 1}                    # older days are not needed
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ledger.with_suffix(".tmp")
        tmp.write_text(json.dumps(days), encoding="utf-8")
        os.replace(tmp, self.ledger)
        self.paid_calls += 1

    def _make(self, role: str, photo: bytes, prompt: str) -> tuple[Path, bool, dict]:
        key = hashlib.sha256(photo + prompt.encode("utf-8") + self.provider.model.encode()).hexdigest()[:24]
        # mock and live never share a cache: a mock picture must never be served as a Nano Banana image
        path = self.dir / self.provider.mode / f"stage-{role}-{key}.png"
        row = {"provider": "google", "model": self.provider.model, "units": 1, "unit": "images",
               "mode": self.provider.mode, "what": f"stage {role}"}
        if path.exists():
            return path, True, row | {"cost_inr": 0.0, "cached": True}
        if self.provider.mode == "live":
            self._reserve()
        data, cost = self.provider.make(role, photo, prompt)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path, False, row | {"cost_inr": cost, "cached": False}

    def _check(self, photo_path: Path, staged: Path) -> tuple[Optional[DesignVerdict], Optional[dict]]:
        if self.llm is None or self.llm.mode == "mock":
            return None, None
        prompt = ("Picture 1 is the shop's product photo. Picture 2 was made from it by an image model. Is the "
                  "product in picture 2 the same design: same item, cut, colours, pattern and embroidery? Small "
                  "changes of light, angle or folds are fine. List what changed if it is not the same.")
        v = self.llm.generate("design", prompt, DesignVerdict, images=[thumbnail(photo_path, 512),
                                                                        thumbnail(staged, 512)])
        row = {"provider": "google", "model": getattr(self.llm, "model", "gemini"), "units": 1, "unit": "calls",
               "mode": "live", "what": "design check", "cost_inr": 0.0, "cached": False}
        return v, row

    def _hand_made(self, role: str, photo: Path, product: str, area, theme, prompt: str = "",
                   about: Optional[str] = None) -> Staged:
        row = {"provider": "owner", "model": ManualFrames.model, "units": 1, "unit": "images", "mode": "manual",
               "what": f"stage {role}", "cost_inr": 0.0, "cached": False}
        about = about or about_for(role, product)
        found = self.provider.find(role)
        if found is None:
            path = MockImages().pick(role, prompt)
            return Staged(role, path, about, False, row | {"mode": "stand-in"},
                          check=f"stand-in: make the {role} picture by hand and save it as {role}.png",
                          stand_in=True)
        out = Staged(role, found, about, False, row)
        if role == "before":
            out.check = "not needed"
        elif self.llm is None or self.llm.mode == "mock":
            out.check = "not checked (mock)"
        else:                                   # a hand-made picture can change the design too: look, never redo
            v, crow = self._check(photo, found)
            out.extra_rows.append(crow)
            out.check = "same" if v.same else "different: " + "; ".join(v.differences)
        return out

    def stage(self, role: str, photo: Path, product: str, area: Optional[str] = None,
              theme: Optional[str] = None, prompt: Optional[str] = None, about: Optional[str] = None) -> Staged:
        """role: a template role, or a free-form shot id with its own prompt and about."""
        photo = Path(photo)
        custom = prompt is not None
        if self.provider.mode == "manual":
            return self._hand_made(role, photo, product, area, theme, prompt or "", about)
        data = photo.read_bytes()
        prompt = prompt if custom else prompt_for(role, product, area, theme)
        path, cached, row = self._make(role, data, prompt)
        out = Staged(role, path, about or about_for(role, product), cached, row)
        if role == "before":
            out.check = "not needed"
            return out
        if self.provider.mode == "mock" or self.llm is None or self.llm.mode == "mock":
            out.check = "not checked (mock)"
            return out
        v, crow = self._check(photo, path)
        out.extra_rows.append(crow)
        if v.same:
            out.check = "same"
            return out
        retry = (prompt + " The last picture changed the design (" + "; ".join(v.differences) +
                 "): keep it identical to the photo.") if custom else prompt_for(role, product, area, theme,
                                                                                  fix=v.differences)
        try:                                               # one retry with the differences named
            path2, cached2, row2 = self._make(role, data, retry)
        except CapReached:
            out.check = "different: " + "; ".join(v.differences)
            return out
        out.extra_rows.append(row2 | {"what": f"stage {role} retry"})
        v2, crow2 = self._check(photo, path2)
        out.extra_rows.append(crow2)
        out.path = path2
        out.check = "same" if v2.same else "different: " + "; ".join(v2.differences)
        return out


def from_env(env: Optional[dict] = None, cache_dir: Optional[Path] = None, client=None,
             llm: Optional[LLM] = None, frames_dir: Optional[Path] = None) -> Stager:
    """frames_dir: hand-made mode (no image model at all, whatever the env says)."""
    env = config.env() if env is None else env
    cache_dir = Path(cache_dir or paths.cache_dir())
    if frames_dir is not None:
        return Stager(ManualFrames(frames_dir), cache_dir, llm=llm,
                      note="hand-made pictures: nothing is paid; missing ones get stand-ins")
    model = env.get("GEMINI_IMAGE_MODEL") or DEFAULT_MODEL
    run_cap = int(env.get("NB_MAX_IMAGES_PER_RUN") or 6)
    day_cap = int(env.get("NB_MAX_IMAGES_PER_DAY") or 30)
    live = (env.get("PROVIDER_MODE") or "mock").strip().lower() == "live"
    allowed = (env.get("ALLOW_PAID_CALLS") or "false").strip().lower() == "true"
    note = ""
    if live and not allowed:
        note = "PROVIDER_MODE=live but ALLOW_PAID_CALLS is not true: Nano Banana mock used, nothing paid"
    elif live and not real_key(env.get("GEMINI_API_KEY")):
        note = "PROVIDER_MODE=live but GEMINI_API_KEY is missing or a placeholder: Nano Banana mock used"
    if live and allowed and real_key(env.get("GEMINI_API_KEY")):
        provider = NanoBanana(env["GEMINI_API_KEY"], client=client, model=model,
                              usd_to_inr=float(env.get("USD_TO_INR") or 92))
    else:
        provider = MockImages(model=model)
    return Stager(provider, cache_dir, run_cap, day_cap, llm=llm, note=note)
