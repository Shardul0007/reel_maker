"""Turn on lip sync for the character's speaking shots of a saved story reel and re-render only those.

    python scripts/lipsync_retry.py ../output/story_v4/spec.json s2 s5 [--reframe]
--reframe also re-makes those shots' first frames and clips with the talking framing (chest-up, face clear).
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import get_providers  # noqa: E402
from render.reel import render_reel  # noqa: E402
from render.story import SPEAKING  # noqa: E402

reframe = "--reframe" in sys.argv
spec_path, ids = Path(sys.argv[1]), {a for a in sys.argv[2:] if not a.startswith("--")}
spec = ReelSpec.model_validate_json(spec_path.read_text(encoding="utf-8"))
for s in spec.scenes:
    if s.id in ids:
        s.source.lip_sync = True
        if reframe and SPEAKING not in s.source.ai_prompt:
            s.source.ai_prompt = s.source.ai_prompt.rstrip(". ") + SPEAKING
            s.source.ai_still_asset_id = s.source.ai_clip_asset_id = s.source.ai_synced_clip_asset_id = None
spec, final, rep = render_reel(spec, get_providers())
out = spec_path.parent
shutil.copyfile(storage.asset_path(spec.shop_id, final), out / "story_reel_lipsync.mp4")
(out / "spec_lipsync.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")
print(json.dumps({"rendered": rep.get("rendered") if isinstance(rep, dict) else str(rep)[:200],
                  "errors": {s.id: s.render.error for s in spec.scenes if s.render.error},
                  "costs": [(c.model, round(c.cost_inr or 0, 2)) for c in rep.costs]},
                 default=str, indent=1))
