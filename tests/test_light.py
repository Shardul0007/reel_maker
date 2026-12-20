"""Milestones 1 and 3: light effects and grades on a flat test frame."""
import numpy as np
import pytest

from reelkit.effects import light, registry
from reelkit.engine.format import PREVIEW

W, H = PREVIEW.size


def _ctx(t, duration=3.0, seed=1):
    return registry.Ctx(t=t, duration=duration, fmt=PREVIEW, seed=seed, image=None, image_m=None, cache={})


def _run(name, t, cache=None, **params):
    eff = registry.get(name)
    frame = np.full((H, W, 3), 0.5, np.float32)
    ctx = _ctx(t)
    if cache is not None:
        ctx.cache = cache
    eff.fn(frame, ctx, eff.params(**params))
    return frame


def test_gobo_darkens_some_areas_and_moves():
    cache = {}
    a, b = _run("gobo", 0.0, cache), _run("gobo", 2.0, cache)
    assert a.min() < 0.4 and a.max() > 0.49                     # shadows and lit gaps
    assert np.abs(a - b).mean() > 0.002                          # it drifts
    assert a[..., 2].mean() / a[..., 0].mean() > 0.999           # shade leans cool, not warm


def test_light_leak_peaks_mid_scene_and_only_brightens():
    early, mid = _run("light_leak", 0.05), _run("light_leak", 1.5)
    assert mid.mean() > early.mean() + 0.02
    assert mid.min() >= 0.5 - 1e-6 and mid[..., 0].mean() > mid[..., 2].mean()   # warm


def test_bokeh_adds_soft_lights_that_drift():
    cache = {}
    a, b = _run("bokeh", 0.0, cache), _run("bokeh", 2.0, cache)
    assert a.max() > 0.6 and (a > 0.52).mean() > 0.005
    assert np.abs(a - b).mean() > 0.001


@pytest.mark.parametrize("preset", sorted(light.GRADES))
def test_grades_keep_the_range_and_do_not_crush(preset):
    ramp = np.tile(np.linspace(0, 255, 256).astype(np.uint8)[None, :, None], (8, 1, 3))
    g = light.grade(ramp, preset)
    lum = g.mean(axis=2)[0]
    assert np.all(np.diff(lum.astype(int)) >= -1)                 # tones stay in order
    assert lum[0] < 25 and lum[-1] > 225                          # blacks stay dark, whites stay bright


def test_every_effect_has_documented_parameters():
    for name in registry.names():
        e = registry.get(name)
        assert e.doc and e.params().model_dump() is not None
