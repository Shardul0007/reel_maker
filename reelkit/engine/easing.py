"""Easing curves (Robert Penner's equations). Every move in a reel goes through one of these: never linear motion.

Each curve maps progress p in [0, 1] to eased progress, with f(0) = 0 and f(1) = 1. Values outside [0, 1] are clamped
first. "back" and "elastic" overshoot on purpose (for pops and bounces), so their output can leave [0, 1].
"""
from __future__ import annotations

import math
from typing import Callable

Ease = Callable[[float], float]


def _clamp(p: float) -> float:
    return 0.0 if p <= 0 else 1.0 if p >= 1 else p


def in_sine(p): return 1 - math.cos(p * math.pi / 2)
def out_sine(p): return math.sin(p * math.pi / 2)
def in_out_sine(p): return -(math.cos(math.pi * p) - 1) / 2


def in_quad(p): return p * p
def out_quad(p): return 1 - (1 - p) ** 2
def in_out_quad(p): return 2 * p * p if p < 0.5 else 1 - (-2 * p + 2) ** 2 / 2


def in_cubic(p): return p ** 3
def out_cubic(p): return 1 - (1 - p) ** 3
def in_out_cubic(p): return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def in_quart(p): return p ** 4
def out_quart(p): return 1 - (1 - p) ** 4
def in_out_quart(p): return 8 * p ** 4 if p < 0.5 else 1 - (-2 * p + 2) ** 4 / 2


def in_quint(p): return p ** 5
def out_quint(p): return 1 - (1 - p) ** 5
def in_out_quint(p): return 16 * p ** 5 if p < 0.5 else 1 - (-2 * p + 2) ** 5 / 2


def in_expo(p): return 0.0 if p == 0 else 2 ** (10 * p - 10)
def out_expo(p): return 1.0 if p == 1 else 1 - 2 ** (-10 * p)


def in_out_expo(p):
    if p in (0, 1):
        return float(p)
    return 2 ** (20 * p - 10) / 2 if p < 0.5 else (2 - 2 ** (-20 * p + 10)) / 2


def in_circ(p): return 1 - math.sqrt(1 - p * p)
def out_circ(p): return math.sqrt(1 - (p - 1) ** 2)
def in_out_circ(p):
    return (1 - math.sqrt(1 - (2 * p) ** 2)) / 2 if p < 0.5 else (math.sqrt(1 - (-2 * p + 2) ** 2) + 1) / 2


_C1 = 1.70158
_C3 = _C1 + 1


def in_back(p): return _C3 * p ** 3 - _C1 * p * p
def out_back(p): return 1 + _C3 * (p - 1) ** 3 + _C1 * (p - 1) ** 2


def in_out_back(p):
    c2 = _C1 * 1.525
    return ((2 * p) ** 2 * ((c2 + 1) * 2 * p - c2)) / 2 if p < 0.5 else \
        ((2 * p - 2) ** 2 * ((c2 + 1) * (p * 2 - 2) + c2) + 2) / 2


def out_elastic(p):
    if p in (0, 1):
        return float(p)
    return 2 ** (-10 * p) * math.sin((p * 10 - 0.75) * (2 * math.pi) / 3) + 1


def out_bounce(p):
    n, d = 7.5625, 2.75
    if p < 1 / d:
        return n * p * p
    if p < 2 / d:
        p -= 1.5 / d
        return n * p * p + 0.75
    if p < 2.5 / d:
        p -= 2.25 / d
        return n * p * p + 0.9375
    p -= 2.625 / d
    return n * p * p + 0.984375


def in_bounce(p): return 1 - out_bounce(1 - p)


def ramp(p):
    """Fast in, slow drift, fast out: the move is still going at the cut, so motion carries across it
    (from the partner's engine, 20 Dec 2026)."""
    return 0.45 * (1 - math.exp(-8 * p)) / (1 - math.exp(-8)) + 0.3 * p + 0.25 * p ** 10


CURVES: dict[str, Ease] = {
    "in_sine": in_sine, "out_sine": out_sine, "in_out_sine": in_out_sine,
    "in_quad": in_quad, "out_quad": out_quad, "in_out_quad": in_out_quad,
    "in_cubic": in_cubic, "out_cubic": out_cubic, "in_out_cubic": in_out_cubic,
    "in_quart": in_quart, "out_quart": out_quart, "in_out_quart": in_out_quart,
    "in_quint": in_quint, "out_quint": out_quint, "in_out_quint": in_out_quint,
    "in_expo": in_expo, "out_expo": out_expo, "in_out_expo": in_out_expo,
    "in_circ": in_circ, "out_circ": out_circ, "in_out_circ": in_out_circ,
    "in_back": in_back, "out_back": out_back, "in_out_back": in_out_back,
    "out_elastic": out_elastic, "in_bounce": in_bounce, "out_bounce": out_bounce,
    "ramp": ramp,
}

# Curves that stay inside [0, 1] and never reverse: safe for camera moves (an overshoot would show the image edge).
MONOTONIC = [k for k in CURVES if not any(s in k for s in ("back", "elastic", "bounce"))]


def ease(name: str, p: float) -> float:
    """Eased progress for p (clamped to [0, 1]). Unknown names raise KeyError: there is no silent linear fallback."""
    return CURVES[name](_clamp(p))
