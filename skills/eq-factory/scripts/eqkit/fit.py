"""Fitting a correction into a host's band budget.

A published correction is typically 8-12 biquads. A host EQ may offer fewer.
Reducing one to the other is a fitting problem, and the only honest way to do it
is to measure the result: compute both composite responses and report the error.
Never eyeball it.

Everything here is deterministic. No random restarts, so the same inputs always
produce the same preset -- a build tool whose output drifts between runs is
worse than useless for A/B comparison.
"""

from __future__ import annotations

import math

from .biquad import GAINED, PASSES, Filter, log_grid, magnitude_db


def _error(a: list[float], b: list[float]) -> tuple[float, float]:
    """(max, rms) difference in dB, after removing the best constant offset.

    Constant offset is removed because overall level is not part of the tonal
    balance -- it is a volume knob. Shape is what we are fitting.
    """
    diff = [x - y for x, y in zip(a, b)]
    off = sum(diff) / len(diff)
    dev = [d - off for d in diff]
    return max(abs(d) for d in dev), math.sqrt(sum(d * d for d in dev) / len(dev))


def fit_error(filters, reference, freqs: list[float] | None = None) -> tuple[float, float]:
    freqs = freqs or log_grid()
    return _error(magnitude_db(filters, freqs), magnitude_db(reference, freqs))


def prune(filters, keep: int, freqs: list[float] | None = None) -> list[Filter]:
    """Greedy backward elimination.

    Repeatedly drop whichever filter changes the composite response least. This
    beats ranking by gain, because a wide 2 dB shelf can matter more than a
    narrow 6 dB notch.
    """
    freqs = freqs or log_grid()
    kept = list(filters)
    if keep >= len(kept):
        return kept
    full = magnitude_db(kept, freqs)
    while len(kept) > keep:
        scored = []
        for i in range(len(kept)):
            trial = kept[:i] + kept[i + 1 :]
            scored.append((_error(magnitude_db(trial, freqs), full)[0], i))
        scored.sort()
        kept.pop(scored[0][1])
    return kept


def clamp_to_host(filters, capability) -> tuple[list[Filter], list[str]]:
    """Force every parameter inside what the host can actually represent."""
    out, notes = [], []
    for f in filters:
        kind, fc, gain, q = f.kind, f.fc, f.gain_db, f.q
        if kind not in capability.kinds:
            notes.append(f"{f}: host has no {kind}; dropped")
            continue
        lo, hi = capability.freq_range_hz
        if not lo <= fc <= hi:
            fc = min(max(fc, lo), hi)
            notes.append(f"{f}: fc clamped to {fc:g} Hz")
        lo, hi = capability.q_range
        if not lo <= q <= hi:
            q = min(max(q, lo), hi)
            notes.append(f"{f}: Q clamped to {q:g}")
        if kind in GAINED:
            lo, hi = capability.gain_range_db
            if not lo <= gain <= hi:
                gain = min(max(gain, lo), hi)
                notes.append(f"{f}: gain clamped to {gain:+g} dB")
        out.append(Filter(kind, fc, gain, q))
    return out, notes


def refine(
    filters,
    reference,
    capability=None,
    freqs: list[float] | None = None,
    rounds: int = 400,
) -> list[Filter]:
    """Coordinate descent on (fc, gain, Q), kinds held fixed.

    Small, dependency-free, and good enough: the search space is smooth and the
    starting point is already close, so this converges in well under a second.
    """
    freqs = freqs or log_grid()
    target = magnitude_db(reference, freqs)

    f_lo, f_hi = capability.freq_range_hz if capability else (10.0, 24000.0)
    q_lo, q_hi = capability.q_range if capability else (0.05, 20.0)
    g_lo, g_hi = capability.gain_range_db if capability else (-30.0, 30.0)

    params = [[f.fc, f.gain_db, f.q] for f in filters]
    kinds = [f.kind for f in filters]

    def build(p):
        return [Filter(k, v[0], v[1], v[2]) for k, v in zip(kinds, p)]

    def cost(p):
        for (fc, g, q), kind in zip(p, kinds):
            if not (f_lo <= fc <= f_hi and q_lo <= q <= q_hi):
                return float("inf")
            if kind in GAINED and not g_lo <= g <= g_hi:
                return float("inf")
        return _error(magnitude_db(build(p), freqs), target)[0]

    step = [[max(1.0, f.fc * 0.15), 1.0, 0.2] for f in filters]
    best = cost(params)
    for _ in range(rounds):
        improved = False
        for i in range(len(params)):
            for j in range(3):
                if j == 1 and kinds[i] in PASSES:
                    continue  # passes have no gain to tune
                for direction in (1, -1):
                    trial = [row[:] for row in params]
                    trial[i][j] += direction * step[i][j]
                    c = cost(trial)
                    if c < best:
                        params, best, improved = trial, c, True
        if not improved:
            step = [[v * 0.5 for v in row] for row in step]
            if max(max(row) for row in step) < 1e-4:
                break
    return build(params)


def fit_to_host(filters, capability, freqs: list[float] | None = None, polish: bool = True):
    """Full pipeline: clamp -> prune to the band budget -> refine -> report."""
    freqs = freqs or log_grid()
    reference = list(filters)

    fitted, notes = clamp_to_host(reference, capability)
    if capability.bands is not None and len(fitted) > capability.bands:
        notes.append(f"pruned {len(fitted)} filters to {capability.bands} bands")
        fitted = prune(fitted, capability.bands, freqs)
    if polish and fitted:
        fitted = refine(fitted, reference, capability, freqs)
        fitted, extra = clamp_to_host(fitted, capability)
        notes.extend(extra)

    max_err, rms_err = fit_error(fitted, reference, freqs)
    report = {
        "filters_in": len(reference),
        "filters_out": len(fitted),
        "max_error_db": max_err,
        "rms_error_db": rms_err,
        "notes": notes,
    }
    return fitted, report
