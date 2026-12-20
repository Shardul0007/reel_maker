"""Milestone 7: Nano Banana staging stays behind PROVIDER_MODE=live and ALLOW_PAID_CALLS=true, under a run cap and a
day cap, cached by photo + prompt so a re-render never pays twice. No test here makes a real call: the live provider
is driven by a fake google-genai client."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from reelkit import stage

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "samples"
PHOTO = S / "blouse_mannequin.png"
KEY = "AIzaSyFAKE-test-key-not-real-0123456789"
LIVE = {"PROVIDER_MODE": "live", "ALLOW_PAID_CALLS": "true", "GEMINI_API_KEY": KEY}


class FakeClient:
    """Stands in for google.genai.Client: records each request, answers with a sample PNG and some usage."""

    def __init__(self, image=S / "character_wearing_blouse.png", fail=False):
        self.calls, self.image, self.fail = [], image, fail
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        if self.fail:
            raise RuntimeError("503 overloaded")
        part = SimpleNamespace(inline_data=SimpleNamespace(data=Path(self.image).read_bytes(), mime_type="image/png"),
                               text=None)
        usage = SimpleNamespace(prompt_token_count=1500, thoughts_token_count=400, candidates_token_count=1120)
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))],
                               usage_metadata=usage)


def stager(tmp_path, env, client=None, **kw):
    return stage.from_env(env, cache_dir=tmp_path, client=client, **kw)


def test_mock_by_default_and_paid_calls_need_both_switches(tmp_path):
    assert stager(tmp_path, {}).provider.mode == "mock"
    s = stager(tmp_path, {"PROVIDER_MODE": "live", "GEMINI_API_KEY": KEY})
    assert s.provider.mode == "mock" and "ALLOW_PAID_CALLS" in s.note
    s = stager(tmp_path, {"PROVIDER_MODE": "live", "ALLOW_PAID_CALLS": "true", "GEMINI_API_KEY": "PLACEHOLDER"})
    assert s.provider.mode == "mock" and "GEMINI_API_KEY" in s.note
    s = stager(tmp_path, {"ALLOW_PAID_CALLS": "true", "GEMINI_API_KEY": KEY})          # mode still mock
    assert s.provider.mode == "mock"
    assert stager(tmp_path, LIVE, FakeClient()).provider.mode == "live"


def test_the_key_is_never_shown(tmp_path):
    s = stager(tmp_path, LIVE, FakeClient())
    assert KEY not in repr(s.provider) and KEY not in str(s.provider.describe()) and KEY not in repr(s)


def test_live_request_sends_the_photo_then_the_prompt_for_a_portrait_image(tmp_path):
    fc = FakeClient()
    s = stager(tmp_path, LIVE, fc)
    out = s.stage("worn", PHOTO, product="maroon zari blouse", area="Paschim Vihar")
    (call,) = fc.calls
    assert call.model == "gemini-nano-banana-3"
    assert call.contents[0].inline_data.data == PHOTO.read_bytes() and isinstance(call.contents[-1], str)
    assert "same" in call.contents[-1].lower() and "maroon zari blouse" in call.contents[-1]
    assert call.config.response_modalities == ["IMAGE"] and call.config.image_config.aspect_ratio == "9:16"
    assert out.path.exists() and out.path.read_bytes() == (S / "character_wearing_blouse.png").read_bytes()
    want = (0.0336 + 1500 * 1.5e-6 + 400 * 7.5e-6) * 92
    assert out.row["cost_inr"] == pytest.approx(want, abs=0.01) and out.row["mode"] == "live" and not out.cached
    assert out.row["provider"] == "google" and out.row["model"] == "gemini-nano-banana-3" and out.row["units"] == 1


def test_same_photo_and_prompt_is_cached_and_never_paid_twice(tmp_path):
    fc = FakeClient()
    s = stager(tmp_path, LIVE, fc)
    a = s.stage("worn", PHOTO, product="maroon zari blouse")
    b = stager(tmp_path, LIVE, fc).stage("worn", PHOTO, product="maroon zari blouse")      # a later run
    assert len(fc.calls) == 1 and b.cached and b.row["cost_inr"] == 0 and b.path.read_bytes() == a.path.read_bytes()
    s.stage("surface", PHOTO, product="maroon zari blouse")                                # another prompt pays
    assert len(fc.calls) == 2


def test_a_mock_picture_is_never_served_as_a_live_one(tmp_path):
    m = stager(tmp_path, {}).stage("worn", PHOTO, product="blouse")
    fc = FakeClient(image=S / "character_waving.png")
    live = stager(tmp_path, LIVE, fc).stage("worn", PHOTO, product="blouse")
    assert len(fc.calls) == 1 and not live.cached and live.path != m.path
    assert live.path.read_bytes() == (S / "character_waving.png").read_bytes()


def test_run_cap_stops_before_the_call(tmp_path):
    fc = FakeClient()
    s = stager(tmp_path, LIVE | {"NB_MAX_IMAGES_PER_RUN": "1"}, fc)
    s.stage("worn", PHOTO, product="blouse")
    with pytest.raises(stage.CapReached, match="per run"):
        s.stage("surface", PHOTO, product="blouse")
    assert len(fc.calls) == 1


def test_day_cap_holds_across_runs(tmp_path):
    fc = FakeClient()
    env = LIVE | {"NB_MAX_IMAGES_PER_DAY": "2"}
    stager(tmp_path, env, fc).stage("worn", PHOTO, product="blouse")
    stager(tmp_path, env, fc).stage("surface", PHOTO, product="blouse")
    with pytest.raises(stage.CapReached, match="per day"):
        stager(tmp_path, env, fc).stage("before", PHOTO, product="blouse")
    assert len(fc.calls) == 2


def test_a_failed_paid_call_still_counts_against_the_caps(tmp_path):
    fc = FakeClient(fail=True)
    s = stager(tmp_path, LIVE | {"NB_MAX_IMAGES_PER_RUN": "1"}, fc)
    with pytest.raises(stage.StageError):
        s.stage("worn", PHOTO, product="blouse")
    with pytest.raises(stage.CapReached):                       # it may have been billed: never assume it was not
        s.stage("worn", PHOTO, product="blouse")
    assert len(fc.calls) == 1


def test_mock_stages_from_the_cached_library_for_free(tmp_path):
    s = stager(tmp_path, {})
    out = s.stage("worn", PHOTO, product="maroon zari blouse")
    assert out.path.exists() and out.row["cost_inr"] == 0 and out.row["mode"] == "mock"
    assert "wearing" in out.about
    assert out.check == "not checked (mock)"


def test_which_roles_a_template_stages():
    assert stage.roles_to_stage("T1") == ["worn", "surface"]
    assert stage.roles_to_stage("T2") == ["before", "after"]              # the product role uses the owner's photo
    assert stage.roles_to_stage("T3") == [] and stage.roles_to_stage("T5") == []
    assert stage.roles_to_stage("T4") == ["look1", "look2", "look3"]


class Judge:
    """A stand-in for the free Gemini key's design check: answers in turn from a list of verdicts."""
    mode, model = "live", "gemini-3.1-flash-lite"

    def __init__(self, *verdicts):
        self.verdicts, self.seen = list(verdicts), []

    def generate(self, task, prompt, schema, images=(), context=None):
        self.seen.append((task, len(images)))
        same, diff = self.verdicts.pop(0)
        return schema(same=same, differences=diff)


def test_a_changed_design_is_made_again_once_with_the_differences_named(tmp_path):
    fc = FakeClient()
    j = Judge((False, ["neckline changed"]), (True, []))
    out = stage.from_env(LIVE, cache_dir=tmp_path, client=fc, llm=j).stage("worn", PHOTO, product="blouse")
    assert out.check == "same" and len(fc.calls) == 2 and j.seen == [("design", 2), ("design", 2)]
    assert "neckline changed" in fc.calls[1].contents[-1]
    assert [r["what"] for r in out.extra_rows] == ["design check", "stage worn retry", "design check"]


def test_a_design_still_changed_after_the_retry_is_flagged(tmp_path):
    fc = FakeClient()
    j = Judge((False, ["colour"]), (False, ["colour", "sleeves"]))
    out = stage.from_env(LIVE, cache_dir=tmp_path, client=fc, llm=j).stage("worn", PHOTO, product="blouse")
    assert out.check.startswith("different") and "sleeves" in out.check and len(fc.calls) == 2


def test_the_before_shot_has_no_product_to_check(tmp_path):
    j = Judge()
    out = stage.from_env(LIVE, cache_dir=tmp_path, client=FakeClient(), llm=j).stage("before", PHOTO, product="x")
    assert out.check == "not needed" and j.seen == []
