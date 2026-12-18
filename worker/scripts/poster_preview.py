"""Free preview of the poster look on an existing background (no model calls). Run from worker/:
    python scripts/poster_preview.py BACKGROUND.png PRODUCT.png OUT.png "kicker | *headline* | sub" [brand] [brand_local]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from providers import ProviderResult  # noqa: E402
from render.post import make_post  # noqa: E402


class FixedImage:
    def __init__(self, data):
        self.data = data

    def generate_background(self, prompt, reference=None, aspect="4:5"):
        return ProviderResult(data=self.data, cost_inr=0.0, model="fixed", units=0, provider="none")


class P:
    pass


bg, prod, out, text = sys.argv[1:5]
p = P()
p.image = FixedImage(Path(bg).read_bytes())
r = make_post(Path(prod).read_bytes(), "x", text, p, style="poster",
              brand=sys.argv[5] if len(sys.argv) > 5 else None, brand_local=sys.argv[6] if len(sys.argv) > 6 else None)
Path(out).write_bytes(r["post"])
print("saved", out)
