"""Render one scene to its own MP4. Owner: Shardul.

Output (docs/contracts.md section 2): 1080x1920, 30 fps, H.264 yuv420p, AAC 44.1 kHz stereo,
+faststart, length = scene.final_duration(). Every scene uses identical settings so the reel joins
with the concat demuxer without re-encoding.
"""
from __future__ import annotations

import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from budget import BudgetExceeded
from models import ReelSpec, Scene
from providers import ProviderResult, Providers
from storage import asset_path, save_generated

from .ffmpeg import FFmpegError, hdr_to_sdr, hdr_transfer, media_duration, run, scene_output_args, wav_duration_bytes
from .hashing import scene_hash
from . import game, transitions
from .poster import poster_ass
from .voice import spoken_text, synthesize
from .captions import ass_filter, build_ass, look_for, sfx_cues, spoken_words
from .sfx import sfx_inputs_and_graph
from .words import word_timings

ZOOM = 0.12  # how far photo scenes zoom or pan
# Gentle motion only (docs/video-model-test.md): fine detail is redrawn when the camera moves a lot.
MOTION_PROMPT = ("{prompt}. Slow gentle camera push-in, subtle natural motion. Everything else stays still "
                 "and unchanged. No new objects appear. No people. No text.")
# With the product on top, the AI background needs room for it: an empty surface, nothing placed on it.
PRODUCT_STAGE = (" An empty display surface or soft backdrop in the centre and lower half of the frame, nothing "
                 "placed on it, shallow depth of field, room for a product to be placed later.")
# Story shots move for real: the shot's own camera move and action (render/story.py). Only the product's design
# is protected; everything else may move.
STORY_MOTION = ("{motion}. Cinematic, smooth and continuous motion from the first frame, natural physics, realistic "
                "detail. Keep the product's design, colours and embroidery exactly as in the first frame. No text, "
                "no logos, no captions.")
CLIP_MIN_S, CLIP_MAX_S = 2.0, 15.0  # what H3 Max Turbo accepts
VIDEO_TRIES = 2                     # then the scene falls back to the still with a slow zoom


def _cover(w: int, h: int) -> str:
    # out_color_matrix: converts BT.2020 or BT.601 sources to the BT.709 every scene is tagged with.
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase:out_color_matrix=bt709:out_range=tv,"
            f"crop={w}:{h},setsar=1")


PUNCH = 0.10      # hook scenes: a quick 10% punch-in over the first 6 frames, so there is motion on frame one
PUNCH_FRAMES = 6


def _zoompan(zoom: str, w: int, h: int, fps: int, frames: int, punch: bool = False) -> str:
    n = max(frames, 1)
    centre_x, centre_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if zoom == "out":
        z, x, y = f"{1 + ZOOM}-{ZOOM}*on/{n}", centre_x, centre_y
    elif zoom == "pan_left":
        z, x, y = f"{1 + ZOOM}", f"(iw-iw/zoom)*(1-on/{n})", centre_y
    elif zoom == "pan_right":
        z, x, y = f"{1 + ZOOM}", f"(iw-iw/zoom)*on/{n}", centre_y
    else:  # "in"
        z, x, y = f"1+{ZOOM}*on/{n}", centre_x, centre_y
    if punch:
        z = f"({z})*(1+{PUNCH}*min(on/{PUNCH_FRAMES},1))"
    # Upscale 2x first: zoompan on a larger frame avoids visible jitter.
    return f"{_cover(w * 2, h * 2)},zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps={fps}"


# Reel language (reels.spec.language) -> Sarvam language code. A scene's voice.language overrides it.
LANGUAGE_CODES = {"hinglish": "hi-IN", "hindi": "hi-IN", "english": "en-IN", "bengali": "bn-IN",
                  "gujarati": "gu-IN", "kannada": "kn-IN", "malayalam": "ml-IN", "marathi": "mr-IN",
                  "odia": "od-IN", "punjabi": "pa-IN", "tamil": "ta-IN", "telugu": "te-IN"}


def voice_language(scene: Scene, spec: ReelSpec) -> str:
    if scene.voice.language:
        return scene.voice.language
    lang = (spec.language or "hinglish").strip()
    return LANGUAGE_CODES.get(lang.lower(), lang if "-" in lang else "hi-IN")


def speaker_voice(scene: Scene, spec: ReelSpec) -> tuple[Optional[str], Optional[str]]:
    """(Gemini TTS voice, who is speaking) for the scene's speaker: narrator, the brand character or a cast member."""
    sp = scene.voice.speaker or "narrator"
    if sp == "brand" and spec.character:
        c = spec.character
    else:
        c = next((m for m in spec.cast if m.get("id") == sp), None)
    if c is None:
        return spec.narrator_voice, "Warm young woman narrating, from Delhi"
    return c.get("voice"), f"{c.get('name', '')}, {c.get('role') or c.get('personality') or ''}".strip(", ")


def _ensure_voice(scene: Scene, spec: ReelSpec, providers: Providers, costs: list[ProviderResult]) -> Optional[Path]:
    if not scene.voice.line:
        scene.voice.audio_asset_id = None
        scene.voice.audio_duration_s = None
        return None
    if not scene.voice.audio_asset_id:
        name, who = speaker_voice(scene, spec)
        r = synthesize(providers, scene.voice.line, scene.voice.style, language=voice_language(scene, spec),
                       speaker=spec.voice.speaker, pace=spec.voice.pace, voice_name=name, who=who)
        costs.append(r)
        scene.voice.audio_asset_id = save_generated(spec.shop_id, r.data, "wav")
        scene.voice.audio_duration_s = wav_duration_bytes(r.data)
    path = asset_path(spec.shop_id, scene.voice.audio_asset_id)
    if scene.voice.audio_duration_s is None:
        scene.voice.audio_duration_s = media_duration(path)
    return path


def clip_seconds(scene: Scene) -> float:
    """Length to ask the video model for: the scene's own length, within what the model accepts."""
    return round(min(max(scene.final_duration(), CLIP_MIN_S), CLIP_MAX_S), 1)


def _checked_still(providers: Providers, prompt: str, make, costs: list[ProviderResult], scene: Scene) -> ProviderResult:
    """Make a still, let the AI check it (render/qa.py) and re-make it once with the problems named if it fails.
    The check costs a fraction of a rupee; a bad still caught here never reaches paid video."""
    from . import qa
    r = make(prompt)
    verdict = qa.check_still(providers, r.data, prompt, costs)
    if not verdict.get("ok", True):
        costs.append(r)          # the first try was paid for too
        problems = "; ".join(verdict.get("problems") or [])[:400]
        r = make(f"{prompt}. Avoid these problems seen in an earlier attempt: {problems}")
        verdict = qa.check_still(providers, r.data, prompt, costs)
        if not verdict.get("ok", True):
            scene.render.error = f"still check: {problems}"[:300]
    scene.source.ai_cuts = verdict.get("details") or []   # free close-up cuts inside the shot
    return r


def _angle_reference(scene: Scene, spec: ReelSpec) -> Optional[Scene]:
    """The earlier scene this shot re-frames (source.angle_of), if its frame exists."""
    if not scene.source.angle_of:
        return None
    ref = next((s for s in spec.scenes if s.id == scene.source.angle_of and s.id != scene.id), None)
    return ref if ref is not None and ref.source.ai_still_asset_id else None


def _ensure_ai_still(scene: Scene, spec: ReelSpec, providers: Providers, costs: list[ProviderResult]) -> Path:
    src = scene.source
    if not src.ai_prompt:
        raise ValueError(f"scene {scene.id}: ai_shot needs source.ai_prompt")
    ref = _angle_reference(scene, spec)
    if ref is not None and src.angle_from != ref.source.ai_still_asset_id:
        src.ai_still_asset_id = None          # the shot it re-frames has a new frame: re-frame again
    if not src.ai_still_asset_id and ref is not None:   # same moment, another camera angle
        from providers.stage import stage_product
        r = stage_product(providers,
                          asset_path(spec.shop_id, src.product_asset_id).read_bytes()
                          if src.product_asset_id and src.product_mode == "staged" else None,
                          src.ai_prompt, previous_shot=asset_path(spec.shop_id, ref.source.ai_still_asset_id).read_bytes(),
                          angle=src.angle)
        costs.append(r)
        src.ai_still_asset_id, src.angle_from = save_generated(spec.shop_id, r.data, "png"), ref.source.ai_still_asset_id
        src.ai_clip_asset_id = src.ai_synced_clip_asset_id = None
        return asset_path(spec.shop_id, src.ai_still_asset_id)
    if not src.ai_still_asset_id:
        char = spec.character if (src.with_character and spec.character and spec.character.get("image_asset_id")) \
            else None
        others = [(m, asset_path(spec.shop_id, m["image_asset_id"]).read_bytes()) for m in spec.cast
                  if m.get("id") in src.cast_ids and m.get("image_asset_id")][: 2 - bool(char)]
        interior = (asset_path(spec.shop_id, spec.interior_asset_id).read_bytes()
                    if src.in_shop and spec.interior_asset_id else None)
        staged = src.product_asset_id and src.product_mode == "staged"
        if staged or char or others or interior:   # product, cast and the real shop inside the scene
            from providers.stage import stage_product
            r = _checked_still(providers, src.ai_prompt, lambda prompt: stage_product(
                providers, asset_path(spec.shop_id, src.product_asset_id).read_bytes() if staged else None,
                prompt, character=char,
                character_photo=asset_path(spec.shop_id, char["image_asset_id"]).read_bytes() if char else None,
                extra_characters=others, interior_photo=interior), costs, scene)
            costs.append(r)
            src.ai_still_asset_id = save_generated(spec.shop_id, r.data, "png")
            src.ai_clip_asset_id = None
            return asset_path(spec.shop_id, src.ai_still_asset_id)
        stage = PRODUCT_STAGE if src.product_asset_id else ""
        r = _checked_still(providers, src.ai_prompt, lambda prompt: providers.image.generate_background(
            prompt.rstrip('. ') + '.' + stage, aspect="9:16"), costs, scene)
        costs.append(r)
        src.ai_still_asset_id = save_generated(spec.shop_id, r.data, "png")
        src.ai_clip_asset_id = None
    return asset_path(spec.shop_id, src.ai_still_asset_id)


@contextmanager
def _video_resolution(providers: Providers, resolution: str):
    """Ask the video provider for this resolution for one call (fal_video reads self.resolution)."""
    live = getattr(providers.video, "_live", providers.video)
    old = getattr(live, "resolution", None)
    if old is None:
        yield
        return
    live.resolution = resolution
    try:
        yield
    finally:
        live.resolution = old


def _ensure_ai_clip(scene: Scene, spec: ReelSpec, providers: Providers,
                    costs: list[ProviderResult], voice: Optional[Path] = None) -> Optional[Path]:
    """Path to the AI clip, or None when the scene shows the still instead (owner's choice, preview, or failed)."""
    src = scene.source
    still = _ensure_ai_still(scene, spec, providers, costs)
    if src.ai_use_still or spec.quality == "preview":
        return None
    want = "480P" if spec.quality == "draft" else "768P"
    if src.ai_clip_asset_id and want == "768P" and src.ai_clip_resolution == "480P" and not src.keep_draft:
        src.ai_clip_asset_id = src.ai_synced_clip_asset_id = None     # final: re-make the draft clip at 768P
    talking = _ensure_talking_clip(scene, spec, providers, still, voice, want, costs)
    if talking is not None:
        return talking
    if not src.ai_clip_asset_id:
        motion = (src.ai_motion or "").rstrip(". ")
        if src.lip_sync and motion:
            motion += (". She talks to the camera: steady, nearly static camera, chest-up, face clearly visible and well "
                       "lit, mouth unobstructed, hands below the chin")
        prompt = (STORY_MOTION.format(motion=motion) if src.ai_motion
                  else MOTION_PROMPT.format(prompt=src.ai_prompt.rstrip(". ")))
        errors = []
        for _ in range(VIDEO_TRIES):
            try:
                with _video_resolution(providers, want):
                    r = providers.video.image_to_video(still.read_bytes(), prompt, duration_s=clip_seconds(scene))
            except BudgetExceeded:
                raise  # out of money is not a failed video: stop the job
            except Exception as exc:  # provider down, timeout, moderation: try again, then use the still
                errors.append(str(exc)[:300])
                continue
            costs.append(r)
            src.ai_clip_asset_id = save_generated(spec.shop_id, r.data, "mp4")
            src.ai_clip_resolution = want
            break
        else:
            src.ai_use_still = True
            scene.render.error = "video failed, showing the still instead: " + " | ".join(errors)
            return None
    return asset_path(spec.shop_id, src.ai_clip_asset_id)


def _ensure_talking_clip(scene: Scene, spec: ReelSpec, providers: Providers, still: Path, voice: Optional[Path],
                         want: str, costs: list[ProviderResult]) -> Optional[Path]:
    """Talking shots (heygen or h3 engine): the whole clip comes from the talking model (render/lipsync.py).
    None means: use the normal Turbo clip (not a talking shot, latentsync engine, or the talking model failed)."""
    from . import lipsync
    src = scene.source
    if not (src.lip_sync and voice and lipsync.engine() in ("heygen", "h3") and lipsync.available(providers)):
        return None
    if src.ai_synced_clip_asset_id and src.ai_synced_from == f"{src.ai_clip_asset_id}:{scene.voice.audio_asset_id}":
        return None    # an earlier LatentSync take still matches this clip and voice: keep it
    key = f"talk:{scene.voice.audio_asset_id}"
    if src.ai_clip_asset_id and src.ai_synced_from in (key, f"h3:{scene.voice.audio_asset_id}"):
        return asset_path(spec.shop_id, src.ai_clip_asset_id)
    try:
        r = lipsync.talking_clip(still, voice, want, scene.voice.style or "")
    except Exception as exc:   # fall back to the Turbo clip (plus LatentSync)
        scene.render.error = "talking clip failed, Turbo clip used: " + str(exc)[:300]
        return None
    costs.append(r)
    src.ai_clip_asset_id = src.ai_synced_clip_asset_id = save_generated(spec.shop_id, r.data, "mp4")
    src.ai_synced_from, src.ai_clip_resolution = key, want
    return asset_path(spec.shop_id, src.ai_clip_asset_id)


def _ensure_lip_sync(scene: Scene, spec: ReelSpec, providers: Providers, clip: Path, voice: Optional[Path],
                     costs: list[ProviderResult]) -> Path:
    """The clip with the character's mouth synced to the voice, or the plain clip if not wanted or it failed."""
    from . import lipsync
    src = scene.source
    if not (src.lip_sync and voice and src.ai_clip_asset_id and lipsync.available(providers)):
        return clip
    if (src.ai_synced_from or "").startswith(("talk:", "h3:")):   # already a whole talking clip
        return clip
    key = f"{src.ai_clip_asset_id}:{scene.voice.audio_asset_id}"
    if src.ai_synced_clip_asset_id and src.ai_synced_from == key:
        return asset_path(spec.shop_id, src.ai_synced_clip_asset_id)
    try:
        r = lipsync.lip_sync(clip, voice)
    except Exception as exc:   # keep the shot with the plain clip
        scene.render.error = "lip sync failed, plain clip used: " + str(exc)[:300]
        return clip
    costs.append(r)
    src.ai_synced_clip_asset_id, src.ai_synced_from = save_generated(spec.shop_id, r.data, "mp4"), key
    return asset_path(spec.shop_id, src.ai_synced_clip_asset_id)


def _previous(scene: Scene, spec: ReelSpec) -> Optional[Scene]:
    """The scene before this one, if it has been rendered (reels render in order)."""
    ids = [s.id for s in spec.scenes]
    if scene.id not in ids or ids.index(scene.id) == 0:
        return None
    prev = spec.scenes[ids.index(scene.id) - 1]
    return prev if prev.render.asset_id else None


SHOT_PUNCH, SHOT_PUNCH_S, SHOT_DRIFT = 0.14, 0.28, 0.05


def _detail_cuts(boxes: list, w: int, h: int, duration: float) -> tuple[list[float], list[str]]:
    """Cut points and crop filters for close-up cuts inside a shot: wide first, then each detail box, each crop
    widened to the frame's 9:16 shape and at least 55% of the width (so a 1K still stays sharp enough)."""
    if not boxes or duration < 2.2:
        return [], []
    boxes = boxes[:1] if duration < 3.4 else boxes[:2]
    cuts = [round(duration * 0.5, 3)] if len(boxes) == 1 else [round(duration * 0.38, 3), round(duration * 0.69, 3)]
    crops = []
    for y0, x0, y1, x1 in boxes:
        cw = max((x1 - x0) * w, (y1 - y0) * h * w / h, 0.55 * w)
        cw = min(cw, 0.9 * w)
        ch = cw * h / w
        cx, cy = (x0 + x1) / 2 * w, (y0 + y1) / 2 * h
        x = max(0.0, min(w - cw, cx - cw / 2))
        y = max(0.0, min(h - ch, cy - ch / 2))
        crops.append(f"crop={int(cw) // 2 * 2}:{int(ch) // 2 * 2}:{int(x)}:{int(y)},scale={w}:{h}:flags=lanczos,setsar=1")
    return cuts, crops


def _shot_energy(w: int, h: int, duration: float, hook: bool) -> str:
    """Story shots keep a slow push-in on top of the AI clip's own motion, so nothing feels static. Only the hook
    opens with a quick zoom-punch; between shots the scene's transition does the work (render/transitions.py)."""
    punch = f"{SHOT_PUNCH}*pow(max(0\\,1-t/{SHOT_PUNCH_S})\\,2)+" if hook else ""
    z = f"(1+{punch}{SHOT_DRIFT}*t/{max(duration, 0.1):.3f})"
    return f",scale=w=trunc({w}*{z}/2)*2:h=trunc({h}*{z}/2)*2:eval=frame,crop={w}:{h},setsar=1"


def _ensure_product(scene: Scene, spec: ReelSpec, h: int) -> Optional[Path]:
    """The owner's product, cut out (original pixels, only scaled) with a soft shadow, as a cached PNG."""
    src = scene.source
    if scene.type != "ai_shot" or not src.product_asset_id or src.product_mode == "staged":
        return None
    if src.product_cutout_asset_id and asset_path(spec.shop_id, src.product_cutout_asset_id).exists():
        return asset_path(spec.shop_id, src.product_cutout_asset_id)
    from PIL import Image
    from .post import _png, _shadow, cut_out
    product, _ = cut_out(asset_path(spec.shop_id, src.product_asset_id).read_bytes())
    target_h = int(h * src.product_scale)
    k = min(target_h / product.height, spec.format.width * 0.86 / product.width)
    product = product.resize((max(1, int(product.width * k)), max(1, int(product.height * k))), Image.LANCZOS)
    shadow = _shadow(product)                      # product.size + 40 px on each side
    canvas = Image.new("RGBA", shadow.size, (0, 0, 0, 0))
    canvas.alpha_composite(shadow, (6, 16))
    canvas.alpha_composite(product, (40, 40))
    src.product_cutout_asset_id = save_generated(spec.shop_id, _png(canvas), "png")
    return asset_path(spec.shop_id, src.product_cutout_asset_id)


def _product_overlay(motion: str, w: int, h: int, duration: float) -> str:
    """overlay= options: centred, resting a little above Instagram's caption area, with gentle motion."""
    base = f"(H*0.86-h)"
    if motion == "float":      # slow up-and-down drift, about 1% of the height
        y = f"{base}+H*0.010*sin(2*PI*t/2.6)"
    elif motion == "rise":     # rises into place over 0.6 s, eased
        y = f"{base}+H*0.18*pow(max(0\\,1-t/0.6)\\,3)"
    else:
        y = base
    return f"x=(W-w)/2:y={y}:eval=frame"


def render_scene(scene: Scene, spec: ReelSpec, providers: Providers,
                 costs: Optional[list[ProviderResult]] = None) -> Scene:
    """Return a copy of the scene with voice/AI assets filled and render.asset_id/hash/status set."""
    costs = costs if costs is not None else []
    scene = scene.model_copy(deep=True)
    fmt = spec.format
    w, h, fps = fmt.width, fmt.height, fmt.fps
    try:
        voice_path = _ensure_voice(scene, spec, providers, costs)
        duration = scene.final_duration()
        frames = round(duration * fps)

        # --- visual input (input 0) ---
        clip = _ensure_ai_clip(scene, spec, providers, costs, voice_path) if scene.type == "ai_shot" else None
        if clip is not None:
            clip = _ensure_lip_sync(scene, spec, providers, clip, voice_path, costs)
        tone = ""
        hook = bool(spec.scenes) and spec.scenes[0].id == scene.id
        if scene.type == "photo_zoom" or (scene.type == "ai_shot" and clip is None):
            if scene.type == "ai_shot":  # the still with a slow zoom (free)
                src = asset_path(spec.shop_id, scene.source.ai_still_asset_id)
            elif not scene.source.asset_id:
                raise ValueError(f"scene {scene.id}: photo_zoom needs source.asset_id")
            else:
                src = asset_path(spec.shop_id, scene.source.asset_id)
            inputs = ["-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}", "-i", str(src)]
            vchain = _zoompan(scene.source.zoom, w, h, fps, frames, punch=hook)
        else:
            if scene.type == "real_clip":
                if not scene.source.asset_id:
                    raise ValueError(f"scene {scene.id}: real_clip needs source.asset_id")
                src = asset_path(spec.shop_id, scene.source.asset_id)
                start = scene.source.start_s or 0.0
                length = (scene.source.end_s - start) if scene.source.end_s else duration
                clip_len = media_duration(src)
                if start > clip_len - 0.2:  # start past the end (clip trimmed or replaced): use its last part
                    start = max(0.0, clip_len - min(length, duration))
            else:  # ai_shot video: trimmed to the scene, its own audio is never mapped
                src = clip
                start, length = 0.0, duration
            inputs = ["-ss", f"{start:.3f}", "-t", f"{min(length, duration):.3f}", "-i", str(src)]
            # HDR phone video is tone-mapped first. If the clip is shorter than the scene, hold its last frame.
            transfer = hdr_transfer(src)
            tone = hdr_to_sdr(transfer) if transfer else ""
            vchain = f"{tone}{_cover(w, h)},fps={fps},tpad=stop_mode=clone:stop_duration={duration:.3f}"
            if scene.type == "ai_shot" and scene.source.ai_motion:   # story shots: energy between shots
                vchain += _shot_energy(w, h, duration, hook)
            vchain += game.freeze_chain(scene.game, bool(scene.source.lip_sync))   # character intro freeze
        if scene.transition == "fade":
            vchain += ",fade=t=in:st=0:d=0.3"
        product = _ensure_product(scene, spec, h)

        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            cuts, crops = ([], []) if (scene.type != "ai_shot" or scene.source.lip_sync) else \
                _detail_cuts(scene.source.ai_cuts, w, h, duration)
            if cuts:   # wide, then close-ups of the still's best details (free extra cuts)
                k = len(cuts) + 1
                edges = [0.0, *cuts, duration + 1.0]
                parts = [f"[0:v]{vchain},split={k}" + "".join(f"[c{i}]" for i in range(k))]
                for i in range(k):
                    crop = f",{crops[i - 1]}" if i else ""
                    parts.append(f"[c{i}]trim={edges[i]:.3f}:{edges[i + 1]:.3f},setpts=PTS-STARTPTS{crop}[d{i}]")
                parts.append("".join(f"[d{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=0[vb]")
                graph = parts
            else:
                graph = [f"[0:v]{vchain}[vb]"]
            next_input = 1
            if product:   # the real product over the AI background (golden rule 1: its pixels are never regenerated)
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}", "-i", str(product)]
                fade = ",fade=t=in:st=0:d=0.35:alpha=1" if scene.source.product_motion == "rise" else ""
                graph.append(f"[{next_input}:v]format=rgba{fade}[prod]")
                graph.append(f"[vb][prod]overlay={_product_overlay(scene.source.product_motion, w, h, duration)}"
                             f":shortest=1[v0]")
                next_input += 1
            else:
                graph.append("[vb]null[v0]")

            # --- text: ASS captions drawn by libass (animated, Hindi shaped by HarfBuzz) ---
            tags = "format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
            text = "" if game.suppresses_text(scene.game) else scene.text.content.strip()
            style = scene.text.style or spec.text_style          # the scene's own style, else the reel's
            words_anim = (scene.text.animation or look_for(style).anim) == "words"
            spoken = spoken_text(scene.voice.line) if (scene.voice.line and voice_path and words_anim) else None
            times = (word_timings(spoken_words(spoken), voice_path, scene.voice.audio_asset_id, providers, costs,
                                  voice_language(scene, spec))
                     if spoken else None)
            if text and style == "poster" and not spoken:     # layered ad design (render/poster.py)
                ass = tmpdir / "text.ass"
                ends = bool(spec.scenes) and scene.id in (spec.scenes[0].id, spec.scenes[-1].id)
                talking = scene.source.lip_sync   # her face stays clear: the text goes to the lower third
                ass.write_text(poster_ass(text, w, h, duration, brand=spec.brand_name if ends else None,
                                          brand_local=spec.brand_local if ends else None,
                                          scale=float(scene.text.scale or 1.0) * (0.85 if talking else 1.0),
                                          top=0.64 if talking else 0.075, dim_top=0.42), encoding="utf-8")
                graph.append(f"[v0]{ass_filter(ass, tmpdir)},{tags}[vt]")
            elif text or spoken:
                ass = tmpdir / "text.ass"
                ass.write_text(build_ass(text, w, h, duration, scene.text.size, scene.text.position,
                                         spec.text_style, voice_s=scene.voice.audio_duration_s,
                                         spoken=spoken, times=times, over=scene.text.look()), encoding="utf-8")
                graph.append(f"[v0]{ass_filter(ass, tmpdir)},{tags}[vt]")
            else:
                graph.append(f"[v0]{tags}[vt]")
            last = bool(spec.scenes) and scene.id == spec.scenes[-1].id
            logo = asset_path(spec.shop_id, spec.logo_asset_id) if (last and spec.logo_asset_id) else None
            if scene.game:   # game layer: mission card, character intro, +XP, mission complete (render/game.py)
                gass = tmpdir / "game.ass"
                gass.write_text(game.game_ass(scene.game, w, h, duration, bool(scene.source.lip_sync)), encoding="utf-8")
                graph.append(f"[vt]{ass_filter(gass, tmpdir)}[vg]")
            else:
                graph.append("[vt]null[vg]")
            if logo is not None and logo.exists():   # the shop's real logo on the last scene (never AI-drawn)
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}", "-i", str(logo)]
                lw = int(w * 0.26)
                graph.append(f"[{next_input}:v]scale={lw}:-1,format=rgba,fade=t=in:st=0.3:d=0.4:alpha=1[logo]")
                graph.append(f"[vg][logo]overlay=x=(W-w)/2:y=H*0.86-h:shortest=1,{tags}[v]")
                next_input += 1
            else:
                graph.append("[vg]null[v]")

            # --- audio: voice padded to the scene length, or silence ---
            if voice_path:
                inputs += ["-i", str(voice_path)]
                graph.append(f"[{next_input}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                             f"apad=whole_dur={duration:.3f}[a0]")
            else:
                inputs += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
                graph.append(f"[{next_input}:a]anull[a0]")
            next_input += 1

            # --- sound effects: whoosh on the hook, pop when text or a sticker lands ---
            cues = sorted(sfx_cues(text, style, hook and not scene.game, scene.text.animation)
                          + game.cues(scene.game, duration, bool(scene.source.lip_sync)))[:4]
            s_in, s_graph, s_labels = sfx_inputs_and_graph(cues, next_input)
            if s_labels:
                inputs += s_in
                graph += s_graph
                graph.append(f"[a0]{''.join(s_labels)}amix=inputs={1 + len(s_labels)}:duration=first:normalize=0,"
                             f"atrim=0:{duration:.3f}[a]")
            else:
                graph.append("[a0]anull[a]")

            # --- transition in from the previous scene's last frame (render/transitions.py) ---
            vout = "[v]"
            prev = _previous(scene, spec)
            if prev is not None and transitions.blends(scene.transition):
                frame = transitions.last_frame(asset_path(spec.shop_id, prev.render.asset_id), tmpdir / "prev.png")
                k = sum(1 for x in inputs if x == "-i")
                inputs += transitions.inputs(frame, fps)
                graph += transitions.graph(scene.transition, k, w, h, fps)
                vout = "[vx]"

            out = tmpdir / "scene.mp4"
            cmd = [*inputs, "-filter_complex", ";".join(graph), "-map", vout, "-map", "[a]",
                   *scene_output_args(w, h, fps, duration), str(out)]
            try:
                run(cmd, cwd=tmpdir)
            except FFmpegError:
                if not tone:
                    raise
                # Tone-mapping failed on an unusual HDR file: render without it rather than fail the scene.
                run([c.replace(tone, "") if isinstance(c, str) else c for c in cmd], cwd=tmpdir)
            scene.render.asset_id = save_generated(spec.shop_id, out.read_bytes(), "mp4")

        scene.render.hash = scene_hash(scene, spec)
        scene.render.status = "ready"
        if not (scene.type == "ai_shot" and scene.source.ai_use_still and scene.render.error):
            scene.render.error = None  # keep the note that the video failed and the still was used
    except Exception as exc:
        scene.render.status = "failed"
        scene.render.error = str(exc)[-2000:]
        raise
    return scene
