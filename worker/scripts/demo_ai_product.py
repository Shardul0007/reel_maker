"""AI video background + the real product on top. Free: reuses the test still and Turbo clip from the
video model test (output/bakeoff). Run from worker/:  python scripts/demo_ai_product.py"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: E402
from config import REPO_ROOT  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import Providers  # noqa: E402
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo  # noqa: E402
from render.reel import render_reel  # noqa: E402

B = REPO_ROOT / "output" / "bakeoff"
OUT = REPO_ROOT / "output" / "ai_product"
SHOP = "demo-ai-product"
still = storage.save_generated(SHOP, (B / "stills" / "festive.png").read_bytes(), "png")
clip = storage.save_generated(SHOP, (B / "turbo_festive_768p_5s.mp4").read_bytes(), "mp4")
prod = storage.save_upload(SHOP, (B / "stills" / "product.png").read_bytes(), "png")
p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
spec = ReelSpec.model_validate({"id": "aip", "shop_id": SHOP, "text_style": "pop", "scenes": [
    {"id": "s1", "type": "ai_shot", "duration_s": 3.0, "text": {"content": "इस *दिवाली* चमकिए", "position": "top"},
     "source": {"ai_prompt": "festive boutique", "ai_still_asset_id": still, "ai_clip_asset_id": clip,
                "product_asset_id": prod, "product_motion": "rise"}},
    {"id": "s2", "type": "ai_shot", "duration_s": 3.0, "text": {"content": "हाथ की *ज़री*", "position": "top"},
     "source": {"ai_prompt": "festive boutique", "ai_still_asset_id": still, "ai_clip_asset_id": clip,
                "product_asset_id": prod, "product_motion": "float", "product_scale": 0.5}}]})
spec, final, report = render_reel(spec, p)
shutil.copyfile(storage.asset_path(SHOP, final), OUT / "ai_product.mp4")
print("rendered", report.rendered, f"{report.seconds:.1f}s ->", OUT / "ai_product.mp4")
