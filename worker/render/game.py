"""Game layer: everyday shop life framed as a video game (research, 19 Dec 2026: docs/game-style-research.md).
Owner: Shardul.

Why: "GTA-style" and "Roblox-style" reels spread because viewers see their own place and people turned into game
heroes. The pieces that carry it are cheap overlays, so the AI makes only the footage and we draw all of this:
- mission: a NEW MISSION card on the hook with 1 to 3 objectives (whoosh + low hit);
- intro:   a character-intro freeze frame: the first second held, colour drained, a name card slides in
           (camera click + whoosh). Talking shots keep moving (lip sync) and only get the card;
- xp:      a "+100 DRIP" popup mid-shot (coin ding);
- complete: MISSION COMPLETE with the objectives ticked (our own four-note fanfare).
Genre words only (mission, side quest, level, XP, NPC). Never a game's name, logo, font, HUD layout, jingle or
its famous phrases ("Mission Passed", "Wasted").

scene.game = {"mission": {"title", "objectives": [...]}, "intro": {"name", "tag"}, "xp": "+100 DRIP",
              "complete": {"title", "objectives": [...]}}   (any subset)
"""
from __future__ import annotations

from .captions import _escape, ass_color, script_font
from .poster import INK, YELLOW, _rounded_rect

FREEZE_S = 1.0      # character intro: how long the first frame is held
GOLD, PANEL, GREEN = "FFC93C", "141018", "39D98A"


def freeze_chain(game: dict, talking: bool) -> str:
    """Video filters that hold and drain the first second for a character intro (not on talking shots)."""
    if not (game or {}).get("intro") or talking:
        return ""
    f = FREEZE_S
    return (f",tpad=start_duration={f}:start_mode=clone,hue=s=0.12:enable='lt(t,{f})',"
            f"eq=contrast=1.15:brightness=-0.04:enable='lt(t,{f})'")


def cues(game: dict, duration: float, talking: bool) -> list[tuple[float, str]]:
    g = game or {}
    out: list[tuple[float, str]] = []
    if g.get("intro"):
        out += [(0.0, "shutter"), (0.15, "whoosh")] if not talking else [(0.2, "whoosh")]
    if g.get("mission"):
        out += [(0.1, "whoosh"), (0.2, "hit")]
    if g.get("xp"):
        out.append((xp_at(duration), "coin"))
    if g.get("complete"):
        out.append((0.25, "fanfare"))
    return sorted(out)[:4]


def xp_at(duration: float) -> float:
    return round(max(0.6, min(duration - 1.0, duration * 0.45)), 2)


def suppresses_text(game: dict) -> bool:
    """A mission or mission-complete card replaces the shot's poster text (the card is the text)."""
    return bool((game or {}).get("mission") or (game or {}).get("complete"))


def game_ass(game: dict, width: int, height: int, duration: float, talking: bool = False) -> str:
    g = game or {}
    W, H = width, height
    font = "Baloo 2 ExtraBold"
    big, mid, small = round(W * 0.085), round(W * 0.055), round(W * 0.048)
    styles = [
        f"Style: Big,{font},{big},{ass_color('FFFFFF')},{ass_color('FFFFFF')},{ass_color(INK)},{ass_color('000000', 0x50)},"
        f"0,0,0,0,100,100,1,0,1,{big * 0.07:.1f},{big * 0.06:.1f},7,0,0,0,1",
        f"Style: Gold,{font},{mid},{ass_color(GOLD)},{ass_color(GOLD)},{ass_color(INK)},{ass_color('000000', 0x50)},"
        f"0,0,0,0,100,100,3,0,1,{mid * 0.08:.1f},{mid * 0.05:.1f},7,0,0,0,1",
        f"Style: Small,{font},{small},{ass_color('FFFFFF')},{ass_color('FFFFFF')},{ass_color(INK)},{ass_color('000000', 0xFF)},"
        f"0,0,0,0,100,100,1,0,1,{small * 0.06:.1f},0,7,0,0,0,1",
        f"Style: XP,{font},{round(W * 0.10)},{ass_color(GOLD)},{ass_color(GOLD)},{ass_color(INK)},{ass_color('000000', 0x40)},"
        f"0,0,0,0,100,100,1,0,1,{W * 0.009:.1f},{W * 0.006:.1f},5,0,0,0,1",
        f"Style: Draw,Arial,20,{ass_color('FFFFFF')},{ass_color('FFFFFF')},{ass_color('000000')},{ass_color('000000', 0xFF)},"
        f"0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
    ]
    head = ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
            "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
            "Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            + "\n".join(styles) + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
            "Effect, Text\n")

    def ts(t: float) -> str:
        t = max(0.0, t)
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

    end = ts(duration + 0.05)
    ev: list[str] = []

    def panel(x, y, w, h, t0, t1, alpha="30", colour=PANEL, layer=0):
        ev.append(f"Dialogue: {layer},{ts(t0)},{ts(t1)},Draw,,0,0,0,,{{\\pos({x:.0f},{y:.0f})\\1c{ass_color(colour)}"
                  f"\\1a&H{alpha}&\\bord0\\shad0\\fad(150,150)\\p1}}{_rounded_rect(w, h, W * 0.03)}{{\\p0}}")

    def checklist(x, y, items, t0, t1, ticked):
        for k, item in enumerate(items[:3]):
            yy = y + k * small * 1.55
            box = small * 0.9
            ev.append(f"Dialogue: 2,{ts(t0 + 0.1 * k)},{ts(t1)},Draw,,0,0,0,,{{\\pos({x:.0f},{yy + small * 0.15:.0f})"
                      f"\\1a&HFF&\\3c{ass_color('FFFFFF')}\\bord{W * 0.004:.1f}\\shad0\\fad(120,150)\\p1}}"
                      f"m 0 0 l {box:.0f} 0 l {box:.0f} {box:.0f} l 0 {box:.0f}{{\\p0}}")
            if ticked:
                t = t0 + 0.35 + 0.18 * k
                ev.append(f"Dialogue: 3,{ts(t)},{ts(t1)},Draw,,0,0,0,,{{\\pos({x:.0f},{yy + small * 0.15:.0f})"
                          f"\\1c{ass_color(GREEN)}\\bord0\\shad0\\fscx40\\fscy40\\t(0,120,\\fscx100\\fscy100)\\fad(0,150)\\p1}}"
                          f"m {box * 0.12:.0f} {box * 0.5:.0f} l {box * 0.4:.0f} {box * 0.82:.0f} l {box * 1.05:.0f} "
                          f"{box * 0.05:.0f} l {box * 1.15:.0f} {box * 0.2:.0f} l {box * 0.42:.0f} {box * 1.05:.0f} "
                          f"l 0 {box * 0.62:.0f}{{\\p0}}")
            ev.append(f"Dialogue: 2,{ts(t0 + 0.1 * k)},{ts(t1)},Small,,0,0,0,,{{\\pos({x + box * 1.6:.0f},{yy:.0f})"
                      f"\\fad(120,150)}}{_escape(item)}")

    def card(label, title, items, t0, t1, ticked, label_colour=GOLD):
        x, y, w = W * 0.07, H * (0.60 if talking else 0.11), W * 0.86   # talking shots: keep the face clear
        h = big * 1.25 + mid * 1.6 + len(items[:3]) * small * 1.55 + W * 0.05
        panel(x, y, w, h, t0, t1)
        ev.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},Draw,,0,0,0,,{{\\pos({x:.0f},{y:.0f})\\1c{ass_color(label_colour)}"
                  f"\\bord0\\shad0\\fad(150,150)\\p1}}m 0 0 l {W * 0.012:.0f} 0 l {W * 0.012:.0f} {h:.0f} l 0 {h:.0f}{{\\p0}}")
        ev.append(f"Dialogue: 2,{ts(t0)},{ts(t1)},Gold,,0,0,0,,{{\\pos({x + W * 0.05:.0f},{y + W * 0.03:.0f})"
                  f"\\1c{ass_color(label_colour)}\\fad(100,150)\\move({x + W * 0.12:.0f},{y + W * 0.03:.0f},"
                  f"{x + W * 0.05:.0f},{y + W * 0.03:.0f},0,180)}}{_escape(label)}")
        ev.append(f"Dialogue: 2,{ts(t0 + 0.08)},{ts(t1)},Big,,0,0,0,,{{\\pos({x + W * 0.05:.0f},{y + W * 0.03 + mid * 1.35:.0f})"
                  f"\\fad(100,150)\\fscx80\\fscy80\\t(0,160,\\fscx105\\fscy105)\\t(160,260,\\fscx100\\fscy100)}}"
                  f"{_escape(title.upper())}")
        checklist(x + W * 0.05, y + W * 0.03 + mid * 1.35 + big * 1.3, items, t0 + 0.25, t1, ticked)

    if g.get("mission"):
        m = g["mission"]
        card("NEW MISSION", m.get("title", ""), m.get("objectives") or [], 0.15, duration - 0.05, ticked=False)
    if g.get("complete"):
        c = g["complete"]
        t1 = duration - 0.05
        card("MISSION COMPLETE", c.get("title", ""), c.get("objectives") or [], 0.25, t1, ticked=True,
             label_colour=GREEN)
    if g.get("intro"):
        it = g["intro"]
        name, tag = (it.get("name") or "").upper(), it.get("tag") or ""
        t0, t1 = 0.12, (FREEZE_S + 0.9 if not talking else 2.0)
        y = H * (0.12 if talking else 0.70)
        nfont = script_font(name) or font
        ev.append(f"Dialogue: 4,{ts(t0)},{ts(t1)},Big,,0,0,0,,{{\\fn{nfont}\\fs{round(big * 1.15)}\\fad(80,200)"
                  f"\\move({-W * 0.4:.0f},{y:.0f},{W * 0.07:.0f},{y:.0f},0,220)}}{_escape(name)}")
        if tag:
            tw = len(tag) * small * 0.58 + W * 0.06
            ty = y + big * 1.45
            ev.append(f"Dialogue: 3,{ts(t0 + 0.12)},{ts(t1)},Draw,,0,0,0,,{{\\pos({W * 0.07:.0f},{ty:.0f})"
                      f"\\1c{ass_color(YELLOW)}\\bord0\\shad0\\fad(80,200)\\p1}}{_rounded_rect(tw, small * 1.5, small * 0.3)}{{\\p0}}")
            ev.append(f"Dialogue: 4,{ts(t0 + 0.12)},{ts(t1)},Small,,0,0,0,,{{\\pos({W * 0.07 + W * 0.03:.0f},"
                      f"{ty + small * 0.2:.0f})\\1c{ass_color(INK)}\\bord0\\fad(80,200)}}{_escape(tag)}")
    if g.get("xp"):
        t0 = xp_at(duration)
        x, y = W * 0.72, H * 0.50
        ev.append(f"Dialogue: 5,{ts(t0)},{ts(t0 + 1.0)},XP,,0,0,0,,{{\\move({x:.0f},{y:.0f},{x:.0f},{y - H * 0.04:.0f},0,1000)"
                  f"\\fscx40\\fscy40\\t(0,140,\\fscx115\\fscy115)\\t(140,240,\\fscx100\\fscy100)\\fad(60,250)}}"
                  f"{_escape(str(g['xp']).upper())}")
    return head + "\n".join(ev) + "\n"
