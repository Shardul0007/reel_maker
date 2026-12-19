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
from render.cast import make_cast  # noqa: E402
from render.character import make_character  # noqa: E402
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
ap.add_argument("--shots", type=int, default=7)
ap.add_argument("--out", default="../output/story")
ap.add_argument("--character", help="character.json from an earlier run (reuse the shop's character)")
ap.add_argument("--no-character", action="store_true")
ap.add_argument("--quality", default="final", choices=["preview", "draft", "final"])
ap.add_argument("--animate", default="key", choices=["key", "all"], help="paid video on key shots only, or all")
ap.add_argument("--format", default="story", choices=["story", "game"], help="game: everyday life as a game mission")
ap.add_argument("--cast", help="cast.json from an earlier run (reuse the shop's recurring customers)")
ap.add_argument("--new-cast", type=int, default=0, help="design N recurring customers (about Rs 3.6 each)")
ap.add_argument("--interior", help="a photo of the shop's real interior")
ap.add_argument("--logo", help="the shop's logo (PNG), pasted on the last shot")
ap.add_argument("--no-critic", action="store_true")
ap.add_argument("--story", help="story.json from an earlier run (skip planning)")
ap.add_argument("--trend", help="a trend's id or name from today's trends for --area (render/trends.py)")
ap.add_argument("--moment", help="a festival or event's id or name from the same list")
ap.add_argument("--city", default="Delhi")
a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
p = get_providers()
print("providers:", p.status())
photos = [Path(x).read_bytes() for x in a.products]
shop = {"name": a.shop, "category": a.category, "area": a.area, "language": "hinglish"}
shop_id = "story-" + "".join(c for c in a.shop.lower() if c.isalnum())[:20]
char = None
if a.character:
    char = json.loads(Path(a.character).read_text(encoding="utf-8"))
elif not a.no_character:
    char, char_costs = make_character(p, shop_id, shop)        # once per shop; reuse it with --character
    (out / "character.json").write_text(json.dumps(char, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.copyfile(storage.asset_path(shop_id, char["image_asset_id"]), out / "character.png")
    print("character:", char["name"], "|", char["description"][:120])
pre_costs = list(char_costs) if not a.character and not a.no_character else []
cast = []
if a.cast:
    cast = json.loads(Path(a.cast).read_text(encoding="utf-8"))
elif a.new_cast:
    cast, cast_costs = make_cast(p, shop_id, shop, a.new_cast)
    pre_costs += cast_costs
    (out / "cast.json").write_text(json.dumps(cast, ensure_ascii=False, indent=2), encoding="utf-8")
    for m in cast:
        shutil.copyfile(storage.asset_path(shop_id, m["image_asset_id"]), out / f"cast_{m['id']}.png")
        print("cast:", m["name"], "|", m["role"])
trend = moment = None
if a.trend or a.moment:
    from render.trends import fetch_trends
    found, trend_costs = fetch_trends(a.area or a.city, a.city, category=a.category or "local shop")
    pre_costs += trend_costs
    pick = lambda q: next((t for t in found if q and q.lower() in (t.get("id", "") + " " + t["name"]).lower()), None)
    trend, moment = pick(a.trend), pick(a.moment)
    print("trend:", trend and trend["name"], "| moment:", moment and moment["name"])
if a.story:
    story, plan_costs = json.loads(Path(a.story).read_text(encoding="utf-8")), []
else:
    story, plan_costs = plan_story(p, shop, a.topic, a.festival, n_shots=a.shots, product_photo=photos[0],
                                   character=char, cast=cast, fmt=a.format, critic=not a.no_critic,
                                   trend=trend, moment=moment)
pre_costs += [c for c in plan_costs if c is not None]
(out / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
print("story:", story["title"], "|", story["concept"])
print("critic:", story.get("review"))
ids = [storage.save_upload(shop_id, b, "png") for b in photos]
interior = storage.save_upload(shop_id, Path(a.interior).read_bytes(), "jpg") if a.interior else None
logo = storage.save_upload(shop_id, Path(a.logo).read_bytes(), "png") if a.logo else None
spec = story_to_spec(story, shop_id, ids, brand=a.shop, brand_local=a.local, festival=a.festival, character=char,
                     animate=a.animate, cast=cast, interior_asset_id=interior, logo_asset_id=logo)
spec.quality = a.quality
music_costs = []
spec = add_ai_music(spec, story.get("concept", ""), music_costs)   # fresh instrumental (Lyria 3), if a fal key is set
spec, final, rep = render_reel(spec, p)
rep.costs += music_costs + pre_costs
shutil.copyfile(storage.asset_path(shop_id, final), out / "story_reel.mp4")
(out / "spec.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")   # to re-render or edit a shot
print(f"done in {rep.seconds:.0f}s, Rs {sum(c.cost_inr for c in rep.costs):.2f} ->", out / "story_reel.mp4")
for c in rep.costs:
    print("  ", c.model, round(c.cost_inr, 2))
