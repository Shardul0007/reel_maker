"""Short sound effects made by FFmpeg itself, so there is nothing to license. Owner: Shardul.

pop:    a soft 'bloop' when text or an offer sticker lands (falling sine, 90 ms)
whoosh: filtered noise swell for the hook's first frame (350 ms)
coin:    two quick bright dings for a "+XP" popup (game layer, render/game.py)
hit:     a low thud under a mission card
fanfare: four rising notes for "mission complete" (our own, not any game's jingle)
shutter: a camera click for a character-intro freeze frame
All are mixed quietly under the voice; SFX help only on motivated moments, so at most four per scene.
"""
from __future__ import annotations

SOURCES = {
    "pop": ("aevalsrc='0.9*sin(2*PI*(950-5200*t)*t)*exp(-38*t)':s=44100:d=0.09", 0.55),
    "whoosh": ("anoisesrc=c=pink:r=44100:a=0.6:d=0.35", 0.35),
    "coin": ("aevalsrc='0.6*sin(2*PI*1319*t)*exp(-25*t)*lt(t,0.08)+0.6*sin(2*PI*1760*t)*exp(-10*(t-0.08))*gte(t,0.08)'"
             ":s=44100:d=0.4", 0.45),
    "hit": ("aevalsrc='0.9*sin(2*PI*(110-70*t)*t)*exp(-8*t)':s=44100:d=0.45", 0.6),
    "fanfare": ("aevalsrc='0.45*(sin(2*PI*523*t)*between(t,0,0.11)+sin(2*PI*659*t)*between(t,0.12,0.23)"
                "+sin(2*PI*784*t)*between(t,0.24,0.35)+(sin(2*PI*1046*t)+0.5*sin(2*PI*1568*t))*gte(t,0.36)"
                "*exp(-2.5*(t-0.36)))':s=44100:d=1.1", 0.4),
    "shutter": ("anoisesrc=c=white:r=44100:a=0.8:d=0.06", 0.35),
}
SHAPE = {
    "pop": "",
    "whoosh": ",highpass=f=500,lowpass=f=5000,afade=t=in:d=0.22:curve=qsin,afade=t=out:st=0.22:d=0.13",
    "coin": "", "hit": ",lowpass=f=400", "fanfare": ",lowpass=f=6000",
    "shutter": ",highpass=f=2000,afade=t=out:st=0.01:d=0.05",
}


def sfx_inputs_and_graph(cues: list[tuple[float, str]], first_input: int) -> tuple[list[str], list[str], list[str]]:
    """FFmpeg inputs, filter lines and output labels for each cue (stereo, 44.1 kHz)."""
    inputs, graph, labels = [], [], []
    for i, (at, kind) in enumerate(cues[:4]):
        src, vol = SOURCES[kind]
        inputs += ["-f", "lavfi", "-i", src]
        ms = int(at * 1000)
        label = f"sfx{i}"
        graph.append(f"[{first_input + i}:a]aformat=sample_fmts=fltp:channel_layouts=stereo{SHAPE[kind]},"
                     f"volume={vol},adelay={ms}|{ms}[{label}]")
        labels.append(f"[{label}]")
    return inputs, graph, labels
