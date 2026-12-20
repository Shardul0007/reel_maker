"""Free checks on a built story, run before (and after) the critic: no model call, no cost.

    hook_late          the first words are not on screen within 3 s
    brand_name         another brand is named (the shop's own name is fine)
    unconfirmed_claim  a claim (best, pure, 100%, guaranteed, delivery in N days...) the owner did not make
    caption_fit        a caption or label does not fit the safe zone or its card
    repeat_hook        the hook was used lately for this shop
    build              the script does not fit its template (raised by templates.build)

Prices and offers are checked by the story schema itself (every amount must come from the owner).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..effects.chat import TYPING
from ..engine.format import PREVIEW, SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP
from ..text import skia_text as st
from .brief import Brief
from .schema import Story

HOOK_BY = 3.0

BRANDS = (
    "Sabyasachi", "Manish Malhotra", "Anita Dongre", "Tarun Tahiliani", "Ritu Kumar", "Masaba", "Fabindia", "Biba",
    "W for Woman", "Aurelia", "Global Desi", "Raymond", "Manyavar", "Mohey", "Zara", "H&M", "Gucci", "Prada",
    "Louis Vuitton", "Chanel", "Dior", "Versace", "Tanishq", "Kalyan", "Malabar", "CaratLane", "Joyalukkas",
    "PC Jeweller", "Haldiram", "Bikanervala", "Bikano", "Starbucks", "Chaayos", "Cafe Coffee Day", "Lakme",
    "Naturals", "VLCC", "Nykaa", "Myntra", "Meesho", "Ajio", "Amazon", "Flipkart", "Nike", "Adidas", "Puma",
    "Bollywood", "Disney", "Barbie",
)

CLAIMS = (
    r"\bbest\b", r"\bno\.?\s*1\b", r"\bnumber\s+one\b", r"\bsabse\b", r"\bcheapest\b", r"\bsasta\b", r"\bsasti\b",
    r"\bguarantee", r"\bwarranty\b", r"\b100\s*%", r"\bpure\b", r"\boriginal\b", r"\bcertified\b", r"\bhallmark",
    r"\bauthentic\b", r"\bimported\b", r"\bhandmade\b", r"\bhand[- ]?made\b", r"\bfree\b", r"\bdelivery\b",
    r"\bsame[- ]day\b", r"\bek\s+din\b", r"\b\d+\s*(?:din|days?|ghante|hours?|hrs?|minute|minutes|mins?)\b",
    r"\bonly\s+(?:one|\d+)\s+left\b", r"\blimited\s+stock\b", r"\bstock\s+khatam\b", r"\bsona\b", r"\bsone\b",
    r"\bgold\s*plated\b", r"\bsilver\b", r"\bchandi\b", r"\bsilk\b", r"\bkhadi\b", r"\borganic\b", r"\bsugar[- ]?free\b",
)


@dataclass
class Problem:
    kind: str
    where: str
    detail: str

    def line(self) -> str:
        return f"[{self.kind}] {self.where}: {self.detail}"


def hook_time(story: Story) -> float:
    """When the first words appear (seconds), from the story alone."""
    start = 0.0
    for s in story.scenes:
        times = [c.start for c in s.captions]
        if s.chat:
            first = s.chat.messages[0]
            times.append(s.chat.start + (TYPING if first.side == "in" else 0.0))
        if times:
            return start + min(times)
        start += s.duration
    return float("inf")


def brand_names(text: str, shop: str = "") -> list[str]:
    own = shop.lower()
    found = []
    for b in BRANDS:
        if b.lower() in own:
            continue
        if re.search(r"(?<![\w])" + re.escape(b) + r"(?![\w])", text, re.IGNORECASE):
            found.append(b)
    return found


def unconfirmed_claims(text: str, brief: Brief) -> list[str]:
    """Claim words in text that the owner's own words do not contain."""
    owner = brief.owner_words()
    out = []
    for pat in CLAIMS:
        for m in re.finditer(pat, text, re.IGNORECASE):
            if not re.search(pat, owner, re.IGNORECASE):
                out.append(m.group(0))
    return out


def texts(story: Story) -> list[tuple[str, str]]:
    """(where, text) for every piece of text that reaches the viewer."""
    out = [("hook", story.hook), ("post caption", story.post_caption)]
    for s in story.scenes:
        name = s.id or s.kind
        out += [(name, c.text) for c in s.captions]
        out += [(f"{name} badge", b.text) for b in s.badges]
        out += [(f"{name} label", p.label) for p in s.panels if p.label]
        if s.chat:
            out += [(f"{name} chat", m.text) for m in s.chat.messages]
        if s.title:
            out.append((f"{name} title", s.title))
    return out


def caption_fit(story: Story) -> list[Problem]:
    fmt = PREVIEW
    W, H = fmt.size
    out = []
    for s in story.scenes:
        for c in s.captions:
            style = st.TextStyle(family=c.font, size=c.size)
            b = st.layout(c.text, style, fmt, accents=c.accents,
                          accent_mode="bar" if c.animation == "slide_up" else "color")
            if b.lines > 3 or b.width > (SAFE_RIGHT - SAFE_LEFT) * W + 1 or b.height > 0.3 * H:
                out.append(Problem("caption_fit", s.id or s.kind,
                                   f"{c.text!r} takes {b.lines} lines and {b.width / W:.0%} of the width; "
                                   f"make it shorter"))
        for p in s.panels:
            if p.label:
                b = st.layout(p.label, st.TextStyle(size=0.034), fmt)
                if b.width > 0.30 * W:
                    out.append(Problem("caption_fit", f"{s.id} label", f"label {p.label!r} is wider than its card"))
    return out


def run(story: Story, script, brief: Brief) -> list[Problem]:
    problems = []
    t = hook_time(story)
    if t > HOOK_BY:
        problems.append(Problem("hook_late", "hook", f"the first words appear at {t:.1f} s; they must by {HOOK_BY:.0f} s"))
    for where, text in texts(story):
        for b in brand_names(text, story.shop.name):
            problems.append(Problem("brand_name", where, f"names the brand {b!r} in {text!r}; name no other brand"))
        for c in unconfirmed_claims(text, brief):
            problems.append(Problem("unconfirmed_claim", where,
                                    f"{c!r} in {text!r} is a claim the owner did not make; remove it"))
    problems += caption_fit(story)
    recent = {h.strip().lower() for h in brief.recent_hooks}
    if story.hook.strip().lower() in recent:
        problems.append(Problem("repeat_hook", "hook", f"{story.hook!r} was used lately; write a new hook"))
    return problems
