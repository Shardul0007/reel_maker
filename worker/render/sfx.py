"""Short sound effects made by FFmpeg itself, so there is nothing to license. Owner: Shardul.

pop:    a soft 'bloop' when text or an offer sticker lands (falling sine, 90 ms)
whoosh: filtered noise swell for the hook's first frame (350 ms)
Both are mixed quietly under the voice; the research found SFX help only on motivated moments, so we never
add more than two per scene.
"""
from __future__ import annotations

SOURCES = {
    "pop": ("aevalsrc='0.9*sin(2*PI*(950-5200*t)*t)*exp(-38*t)':s=44100:d=0.09", 0.55),
    "whoosh": ("anoisesrc=c=pink:r=44100:a=0.6:d=0.35", 0.35),
}
SHAPE = {
    "pop": "",
    "whoosh": ",highpass=f=500,lowpass=f=5000,afade=t=in:d=0.22:curve=qsin,afade=t=out:st=0.22:d=0.13",
}


def sfx_inputs_and_graph(cues: list[tuple[float, str]], first_input: int) -> tuple[list[str], list[str], list[str]]:
    """FFmpeg inputs, filter lines and output labels for each cue (stereo, 44.1 kHz)."""
    inputs, graph, labels = [], [], []
    for i, (at, kind) in enumerate(cues[:2]):
        src, vol = SOURCES[kind]
        inputs += ["-f", "lavfi", "-i", src]
        ms = int(at * 1000)
        label = f"sfx{i}"
        graph.append(f"[{first_input + i}:a]aformat=sample_fmts=fltp:channel_layouts=stereo{SHAPE[kind]},"
                     f"volume={vol},adelay={ms}|{ms}[{label}]")
        labels.append(f"[{label}]")
    return inputs, graph, labels
