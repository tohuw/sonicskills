"""RBJ Audio EQ Cookbook biquads, and the magnitude response of a filter chain.

Everything downstream depends on this module being right, so it is deliberately
plain: the cookbook formulas, transcribed, with no cleverness.

Reference: Robert Bristow-Johnson, "Audio EQ Cookbook",
https://webaudio.github.io/Audio-EQ-Cookbook/audio-eq-cookbook.html
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, replace

HIGHPASS = "highpass"
LOWSHELF = "lowshelf"
PEAK = "peak"
HIGHSHELF = "highshelf"
LOWPASS = "lowpass"

KINDS = (HIGHPASS, LOWSHELF, PEAK, HIGHSHELF, LOWPASS)
SHELVES = (LOWSHELF, HIGHSHELF)
PASSES = (HIGHPASS, LOWPASS)
GAINED = (LOWSHELF, PEAK, HIGHSHELF)  # kinds where gain_db means anything

DEFAULT_FS = 48000.0


@dataclass(frozen=True)
class Filter:
    """One biquad section.

    gain_db is ignored for highpass/lowpass, which have no gain parameter.
    """

    kind: str
    fc: float
    gain_db: float = 0.0
    q: float = 0.7071

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown filter kind {self.kind!r}; expected one of {KINDS}")
        if self.fc <= 0:
            raise ValueError(f"fc must be positive, got {self.fc}")
        if self.q <= 0:
            raise ValueError(f"q must be positive, got {self.q}")

    def with_(self, **changes) -> "Filter":
        return replace(self, **changes)

    def __str__(self) -> str:
        if self.kind in PASSES:
            return f"{self.kind} {self.fc:g} Hz Q {self.q:.2f}"
        return f"{self.kind} {self.fc:g} Hz {self.gain_db:+.2f} dB Q {self.q:.2f}"


def coefficients(f: Filter, fs: float = DEFAULT_FS) -> tuple[list[float], list[float]]:
    """Normalised (a0 == 1) biquad coefficients for one filter."""
    a_ = 10.0 ** (f.gain_db / 40.0)  # cookbook's A, amplitude for half the gain
    w0 = 2.0 * math.pi * f.fc / fs
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * f.q)

    if f.kind == PEAK:
        b = [1 + alpha * a_, -2 * cw, 1 - alpha * a_]
        a = [1 + alpha / a_, -2 * cw, 1 - alpha / a_]
    elif f.kind == LOWSHELF:
        t = 2 * math.sqrt(a_) * alpha
        b = [
            a_ * ((a_ + 1) - (a_ - 1) * cw + t),
            2 * a_ * ((a_ - 1) - (a_ + 1) * cw),
            a_ * ((a_ + 1) - (a_ - 1) * cw - t),
        ]
        a = [
            (a_ + 1) + (a_ - 1) * cw + t,
            -2 * ((a_ - 1) + (a_ + 1) * cw),
            (a_ + 1) + (a_ - 1) * cw - t,
        ]
    elif f.kind == HIGHSHELF:
        t = 2 * math.sqrt(a_) * alpha
        b = [
            a_ * ((a_ + 1) + (a_ - 1) * cw + t),
            -2 * a_ * ((a_ - 1) + (a_ + 1) * cw),
            a_ * ((a_ + 1) + (a_ - 1) * cw - t),
        ]
        a = [
            (a_ + 1) - (a_ - 1) * cw + t,
            2 * ((a_ - 1) - (a_ + 1) * cw),
            (a_ + 1) - (a_ - 1) * cw - t,
        ]
    elif f.kind == HIGHPASS:
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif f.kind == LOWPASS:
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    else:  # pragma: no cover - guarded in __post_init__
        raise ValueError(f.kind)

    return [x / a[0] for x in b], [x / a[0] for x in a]


def log_grid(f_lo: float = 15.0, f_hi: float = 20000.0, n: int = 800) -> list[float]:
    """Log-spaced frequency grid. 800 points is plenty for dB-accurate work."""
    lo, hi = math.log10(f_lo), math.log10(f_hi)
    return [10.0 ** (lo + i * (hi - lo) / (n - 1)) for i in range(n)]


def magnitude_db(
    filters, freqs: list[float] | None = None, fs: float = DEFAULT_FS
) -> list[float]:
    """Summed magnitude response, in dB, of a cascade of filters.

    Cascading is multiplication of transfer functions, which is addition in dB.
    Filters are linear and time invariant, so order does not matter here.
    """
    freqs = log_grid() if freqs is None else freqs
    coeffs = [coefficients(f, fs) for f in filters]
    out = []
    for freq in freqs:
        w = 2.0 * math.pi * freq / fs
        z1 = cmath.exp(-1j * w)
        z2 = z1 * z1
        total = 0.0
        for b, a in coeffs:
            num = b[0] + b[1] * z1 + b[2] * z2
            den = a[0] + a[1] * z1 + a[2] * z2
            total += 20.0 * math.log10(abs(num) / abs(den))
        out.append(total)
    return out


def at(filters, freq: float, fs: float = DEFAULT_FS) -> float:
    """Response in dB at a single frequency."""
    return magnitude_db(filters, [freq], fs)[0]
