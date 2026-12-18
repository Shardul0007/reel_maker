"""Re-render a saved story reel at another quality; only what changed is paid for.

    python scripts/rerender.py ../output/story_v5/spec.json draft
    python scripts/rerender.py ../output/story_v5/spec.json final --keep s1,s3   # keep those 480P drafts
Writes story_reel_<quality>.mp4 and spec_<quality>.json next to the spec.
"""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import get_providers  # noqa: E402
from render.reel import render_reel  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("spec")
ap.add_argument("quality", choices=["preview", "draft", "final"])
ap.add_argument("--keep", default="", help="scene ids whose 480P draft clip is good enough")
a = ap.parse_args()
path = Path(a.spec)
spec = ReelSpec.model_validate_json(path.read_text(encoding="utf-8"))
spec.quality = a.quality
for s in spec.scenes:
    s.source.keep_draft = s.id in set(filter(None, a.keep.split(",")))
spec, final, rep = render_reel(spec, get_providers())
shutil.copyfile(storage.asset_path(spec.shop_id, final), path.parent / f"story_reel_{a.quality}.mp4")
(path.parent / f"spec_{a.quality}.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")
print("re-rendered:", rep.rendered, "reused:", rep.reused)
for c in rep.costs:
    print(f"   {c.model} {c.cost_inr or 0:.2f}")
print(f"total Rs {sum(c.cost_inr or 0 for c in rep.costs):.2f}")
print({s.id: (s.source.ai_clip_resolution if not s.source.ai_use_still else "still") for s in spec.scenes})
