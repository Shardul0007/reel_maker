"""Make a story reel end to end: Gemini writes the story, Nano Banana stages the product, H3 Max Turbo animates
every shot fresh, Sarvam speaks. Costs about Rs 80 for 5 shots (about 17 s) with live keys; free in mock mode.
Run from worker/:
    python scripts/story_reel.py PRODUCT.png "Diwali blouse collection" --shop "Gupta Boutique" \
        --local "गुप्ता बुटीक" --category "Blouse boutique" --area "Paschim Vihar" --festival diwali --out ../output/story
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: E402
from providers import get_providers  # noqa: E402
from render.ai_music import add_ai_music  # noqa: E402
from render.reel import render_reel  # noqa: E402
from render.story import plan_story, story_to_spec  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("products", nargs="+", help="product photo(s)")
ap.add_argument("topic")
ap.add_argument("--shop", required=True)
ap.add_argument("--local")
ap.add_argument("--category", default="")
ap.add_argument("--area", default="")
ap.add_argument("--festival")
ap.add_argument("--shots", type=int, default=5)
ap.add_argument("--out", default="../output/story")
a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
p = get_providers()
print("providers:", p.status())
photos = [Path(x).read_bytes() for x in a.products]
shop = {"name": a.shop, "category": a.category, "area": a.area, "language": "hinglish"}
story, _ = plan_story(p, shop, a.topic, a.festival, n_shots=a.shots, product_photo=photos[0])
(out / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
print("story:", story["title"], "|", story["concept"])
shop_id = "story-" + "".join(c for c in a.shop.lower() if c.isalnum())[:20]
ids = [storage.save_upload(shop_id, b, "png") for b in photos]
spec = story_to_spec(story, shop_id, ids, brand=a.shop, brand_local=a.local, festival=a.festival)
music_costs = []
spec = add_ai_music(spec, story.get("concept", ""), music_costs)   # fresh instrumental (Lyria 3), if a fal key is set
spec, final, rep = render_reel(spec, p)
rep.costs += music_costs
shutil.copyfile(storage.asset_path(shop_id, final), out / "story_reel.mp4")
(out / "spec.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")   # to re-render or edit a shot
print(f"done in {rep.seconds:.0f}s, Rs {sum(c.cost_inr for c in rep.costs):.2f} ->", out / "story_reel.mp4")
for c in rep.costs:
    print("  ", c.model, round(c.cost_inr, 2))
