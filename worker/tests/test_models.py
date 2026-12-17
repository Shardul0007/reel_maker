import pytest

from models import ReelSpec, Scene, SceneChange, SmartEditPatch, apply_patch
from render.hashing import needs_render, scene_hash


def make_spec():
    return ReelSpec(id="r", shop_id="shop", scenes=[
        Scene(id="s1", type="photo_zoom", voice={"line": "hello", "audio_asset_id": "a1", "audio_duration_s": 4.0}),
        Scene(id="s2", type="ai_shot", source={"ai_prompt": "lights", "ai_still_asset_id": "x", "ai_clip_asset_id": "y"}),
    ])


def test_final_duration_fits_voice():
    spec = make_spec()
    assert spec.scene("s1").final_duration() == pytest.approx(4.4)
    assert spec.scene("s2").final_duration() == 3.0


def test_hash_changes_only_with_render_inputs():
    spec = make_spec()
    s = spec.scene("s1")
    h = scene_hash(s, spec)
    s.render.status = "ready"            # render bookkeeping does not affect the hash
    assert scene_hash(s, spec) == h
    s.text.content = "new"
    assert scene_hash(s, spec) != h


def test_needs_render_uses_cached_file():
    spec = make_spec()
    s = spec.scene("s1")
    assert needs_render(s, spec)
    s.render.asset_id, s.render.hash = "file", scene_hash(s, spec)
    assert not needs_render(s, spec)


def test_patch_voice_line_clears_audio_and_bumps_version():
    spec = make_spec()
    new = apply_patch(spec, SmartEditPatch(scene_id="s1", changes=[SceneChange(field="voice.line", value="naya")]))
    assert new.scene("s1").voice.audio_asset_id is None
    assert new.version == spec.version + 1
    assert spec.scene("s1").voice.line == "hello"   # original untouched


def test_patch_ai_prompt_clears_still_and_clip():
    new = apply_patch(make_spec(), SmartEditPatch(scene_id="s2", changes=[SceneChange(field="source.ai_prompt", value="diyas")]))
    assert new.scene("s2").source.ai_still_asset_id is None
    assert new.scene("s2").source.ai_clip_asset_id is None


def test_patch_rejects_fields_outside_the_list():
    with pytest.raises(ValueError):
        apply_patch(make_spec(), SmartEditPatch(scene_id="s1", changes=[SceneChange(field="type", value="real_clip")]))
