"""Headroom discipline.

A listening preset is not finished when it sounds right. It is finished when it
sounds right AND cannot clip the output device. Digital audio inside a mixer is
floating point, so nothing goes wrong until the signal reaches the DAC -- at
which point anything above 0 dBFS is hard-clipped.

A headphone correction almost always wants a bass boost, so its composite
response peaks well above 0 dB. Hosts with a preamp control solve this by
attenuating everything. Hosts without one need the mirror-shelf identity below.
"""

from __future__ import annotations

from .biquad import (
    GAINED,
    HIGHSHELF,
    LOWSHELF,
    Filter,
    log_grid,
    magnitude_db,
)

# Slack for floating point: a composite peak this close to 0 dBFS is at 0 dBFS.
_EPS_DB = 1e-6


def peak_db(filters, freqs: list[float] | None = None) -> float:
    """Highest point of the composite response. This is the clipping risk."""
    if not filters:
        return 0.0
    return max(magnitude_db(filters, freqs or log_grid()))


def required_preamp_db(filters, freqs: list[float] | None = None) -> float:
    """Attenuation needed so the composite cannot exceed 0 dBFS. Never positive."""
    return -max(0.0, peak_db(filters, freqs))


def clips(filters, freqs: list[float] | None = None, tolerance: float = 0.0) -> bool:
    return peak_db(filters, freqs) > tolerance


def mirror_shelf(f: Filter) -> Filter:
    """Turn a shelf upside down: lowshelf(+G) <-> highshelf(-G).

    These are the same curve shape offset by a constant G dB, exactly -- not
    approximately. Verified in the test suite to better than 1e-6 dB across a
    sweep of gains, corners and Q values.

    That identity is how a host with no preamp control still gets one. Instead
    of "boost the bass by 6 dB and attenuate everything by 6 dB", write "cut
    everything above the corner by 6 dB". Same tonal balance, no preamp needed,
    and the composite peak drops by exactly G.
    """
    if f.kind == LOWSHELF:
        return f.with_(kind=HIGHSHELF, gain_db=-f.gain_db)
    if f.kind == HIGHSHELF:
        return f.with_(kind=LOWSHELF, gain_db=-f.gain_db)
    raise ValueError(f"mirror_shelf needs a shelf, got {f.kind}")


def fold_preamp(
    filters,
    freqs: list[float] | None = None,
    max_deepen_db: float = 12.0,
    ceiling_db: float = 0.0,
):
    """Bake the required preamp into the filter set, without a preamp control.

    Two stages, in this order because the first is free and the second is not:

    1. Mirror boost-shaped shelves, largest first, until the composite sits at
       or below 0 dBFS. Mirroring is exact, so this changes overall level and
       nothing else. Stop as soon as it is enough -- every mirror spends
       loudness, so over-mirroring makes the preset needlessly quiet.
    2. If shelves alone were not enough, deepen one of them past its mirrored
       value to swallow the remainder. This is NOT free: it tilts the balance
       either side of the corner by however much it had to deepen, typically a
       fraction of a dB.

    `ceiling_db` aims below 0 dBFS on purpose. Callers that quantize afterwards
    need a little slack, because rounding filter parameters to what a preset file
    stores can nudge the composite back up by a fraction of a dB.

    Returns (filters, residual_db). residual_db is measured against 0 dBFS, not
    against the ceiling: 0.0 means the set is fully self-limiting, anything above
    that is attenuation the host still owes and the caller has to deal with.
    """
    freqs = freqs or log_grid()
    out = list(filters)
    if peak_db(out, freqs) <= ceiling_db:
        return out, 0.0

    shelves = sorted(
        (i for i, f in enumerate(out) if f.kind in (LOWSHELF, HIGHSHELF) and f.gain_db > 0),
        key=lambda i: -out[i].gain_db,
    )
    for i in shelves:
        if peak_db(out, freqs) <= ceiling_db:
            break
        out[i] = mirror_shelf(out[i])

    for _ in range(24):
        peak = peak_db(out, freqs)
        if peak <= ceiling_db + 1e-9:
            break
        best = None
        for i, f in enumerate(out):
            if f.kind != HIGHSHELF or f.gain_db >= 0:
                continue
            deepened = f.gain_db - (peak - ceiling_db) - _EPS_DB
            if abs(deepened - f.gain_db) > max_deepen_db:
                continue
            trial = list(out)
            trial[i] = f.with_(gain_db=deepened)
            candidate_peak = peak_db(trial, freqs)
            if best is None or candidate_peak < best[0]:
                best = (candidate_peak, trial)
        if best is None or best[0] >= peak - 1e-9:
            break
        out = best[1]

    residual = peak_db(out, freqs)
    return out, (0.0 if residual <= _EPS_DB else residual)


def is_cut_only(filters) -> bool:
    """True if no filter boosts. Overlays stacked on a 0 dBFS base must satisfy this."""
    return all(f.gain_db <= 0 for f in filters if f.kind in GAINED)


def overlay_cost_db(intent) -> float:
    """Loudness an intent costs when applied as a cut-only overlay.

    An overlay cannot boost, so "raise X by G" must be spelled "cut everything
    that is not X by G". The cost is the full G.

    An intent that is already cut-shaped -- warmth, de-harshness -- costs
    nothing as an overlay. Those are the ones overlays are unambiguously best at.
    """
    return max(0.0, max((f.gain_db for f in intent if f.kind in GAINED), default=0.0))


def refit_cost_db(base, intent, freqs: list[float] | None = None) -> float:
    """Loudness the same intent costs when refitted into the base preset.

    A refit re-references the whole curve around the new composite peak, so it
    pays only for however far the intent pushes that peak HIGHER than it already
    was -- the base's own peak was going to be normalised away regardless.
    Intents that sit well below the existing peak are therefore nearly free this
    way, which is the whole argument for hot-swapping instead of stacking.
    """
    freqs = freqs or log_grid()
    before = peak_db(base, freqs)
    after = peak_db(list(base) + list(intent), freqs)
    return max(0.0, after - before)


def tax_table(base, intents: dict, freqs: list[float] | None = None) -> list[dict]:
    """Per-intent comparison of overlay cost vs refit cost, in dB."""
    freqs = freqs or log_grid()
    rows = []
    for name, filters in intents.items():
        overlay = overlay_cost_db(filters)
        refit = refit_cost_db(base, filters, freqs)
        rows.append(
            {
                "intent": name,
                "overlay_db": overlay,
                "refit_db": refit,
                "hotswap_saves_db": overlay - refit,
            }
        )
    return rows
