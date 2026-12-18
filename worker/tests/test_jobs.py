"""Job runner and AI-scene tests in mock mode with a local store. They never call a paid API."""
import io

import pytest
from PIL import Image

import config
import storage
from jobs import LocalStore, run_pending
from models import ReelSpec, Scene
from providers import ProviderResult, Providers
from providers.base import VideoAI
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from render.ffmpeg import media_duration
from render.scene import clip_seconds, render_scene


@pytest.fixture()
def media(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDIA_DIR", tmp_path)
    monkeypatch.setattr(storage, "LOCAL_MEDIA_DIR", tmp_path)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    return tmp_path


def mocks(**over) -> Providers:
    p = dict(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    p.update(over)
    return Providers(**p)


class CountingVideo(VideoAI):
    """Records the lengths asked for; can fail and can charge."""

    def __init__(self, fail: bool = False, cost: float = 0.0) -> None:
        self.asked, self.fail, self.cost = [], fail, cost

    def image_to_video(self, image, prompt, duration_s=5.0):
        self.asked.append(duration_s)
        if self.fail:
            raise RuntimeError("provider down")
        r = MockVideo().image_to_video(image, prompt, duration_s + 0.2)  # real models run a bit long
        return ProviderResult(data=r.data, cost_inr=self.cost, model="test-video", units=duration_s, provider="fal")


def _spec(shop: str, **ai) -> ReelSpec:
    buf = io.BytesIO()
    Image.new("RGB", (800, 1000), (200, 60, 60)).save(buf, format="JPEG")
    photo = storage.save_upload(shop, buf.getvalue(), "jpg")
    return ReelSpec.model_validate({
        "id": "reel-1", "shop_id": shop, "format": {"width": 360, "height": 640, "fps": 30},
        "scenes": [
            {"id": "s1", "type": "ai_shot", "duration_s": 3.3, "text": {"content": "Diwali"},
             "source": {"ai_prompt": "diyas on a wooden counter", **ai}},
            {"id": "s2", "type": "photo_zoom", "duration_s": 2.0, "source": {"asset_id": photo}},
        ]})


def test_ai_clip_asks_for_the_scene_length_and_is_trimmed(media):
    spec, video = _spec("shop-a"), CountingVideo()
    scene = render_scene(spec.scenes[0], spec, mocks(video=video))
    assert video.asked == [3.3] == [clip_seconds(spec.scenes[0])]
    out = storage.asset_path("shop-a", scene.render.asset_id)
    assert abs(media_duration(out) - 3.3) < 0.1   # the extra 0.2 s was trimmed


def test_use_still_skips_the_video_call(media):
    spec, video = _spec("shop-b", ai_use_still=True), CountingVideo()
    scene = render_scene(spec.scenes[0], spec, mocks(video=video))
    assert video.asked == [] and scene.render.status == "ready"
    assert scene.source.ai_still_asset_id and not scene.source.ai_clip_asset_id


def test_video_failing_twice_falls_back_to_the_still(media):
    spec, video = _spec("shop-c"), CountingVideo(fail=True)
    scene = render_scene(spec.scenes[0], spec, mocks(video=video))
    assert len(video.asked) == 2
    assert scene.source.ai_use_still is True and scene.render.status == "ready"
    assert "video failed" in scene.render.error


def test_job_runner_renders_a_reel_and_records_everything(media, tmp_path):
    store = LocalStore(tmp_path / "db")
    spec = _spec("shop-d")
    store.insert("shops", {"id": "shop-d", "monthly_cost_limit_inr": 300})
    store.insert("reels", {"id": "reel-1", "shop_id": "shop-d", "spec": spec.model_dump(mode="json")})
    store.insert("jobs", {"type": "scene_ai_still", "shop_id": "shop-d", "status": "queued", "attempts": 0,
                          "payload": {"reel_id": "reel-1", "scene_id": "s1"}})
    store.insert("jobs", {"type": "reel_render", "shop_id": "shop-d", "status": "queued", "attempts": 0,
                          "payload": {"reel_id": "reel-1"}})
    video = CountingVideo(cost=12.5)
    done = run_pending(store, mocks(video=video))

    assert [j["status"] for j in done] == ["done", "done"], done
    reel = store.select("reels", id="reel-1")[0]
    assert reel["status"] == "ready" and reel["final_asset_id"]
    kinds = {a["kind"] for a in store.select("assets", shop_id="shop-d")}
    assert {"ai_still", "ai_clip", "scene_render", "reel_render"} <= kinds
    costs = store.select("costs", shop_id="shop-d")
    assert len(costs) == 1 and costs[0]["provider"] == "fal" and costs[0]["cost_inr"] == 12.5
    assert len(store.select("reel_versions", reel_id="reel-1")) == 1


def test_job_fails_without_retry_when_the_shop_is_over_its_limit(media, tmp_path):
    store = LocalStore(tmp_path / "db")
    spec = _spec("shop-e")
    store.insert("shops", {"id": "shop-e", "monthly_cost_limit_inr": 10})   # a 3.3 s clip is about Rs 12
    store.insert("reels", {"id": "reel-1", "shop_id": "shop-e", "spec": spec.model_dump(mode="json")})
    store.insert("jobs", {"type": "reel_render", "shop_id": "shop-e", "status": "queued", "attempts": 0,
                          "payload": {"reel_id": "reel-1"}})
    video = CountingVideo(cost=12.5)
    done = run_pending(store, mocks(video=video))
    assert done[0]["status"] == "failed" and done[0]["error"].startswith("budget")
    assert video.asked == [] and store.select("costs") == []
