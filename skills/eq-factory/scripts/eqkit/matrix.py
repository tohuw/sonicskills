"""The factory: correction x intent -> a family of verified presets.

Two build modes, and the choice is not cosmetic.

overlay
    One base preset carrying the correction, plus a small preset per intent
    meant to run on a second EQ instance above it. Composable -- N intents give
    2^N combinations from N+1 files -- and the correction stays in one place.
    Cost: the base already peaks at 0 dBFS, so overlays must be cut-only, and
    each one spends its full magnitude in loudness.

hotswap
    One self-contained preset per combination, each refitted and re-referenced
    around its own composite peak. Costs only however far the intent pushes past
    the peak that was already there, which for anything away from the peak is
    much less than the overlay tax. Handles intents that do not decompose --
    changing a filter's Q or centre frequency rather than its level -- which
    overlays cannot express at all. Cost: 2^N files, and every one has to be
    regenerated when the correction changes. That is what this module is for.

Use headroom.tax_table() to see the tradeoff in dB for a specific case before
choosing.
"""

from __future__ import annotations

from .biquad import GAINED, SHELVES, log_grid
from .fit import fit_to_host
from .headroom import fold_preamp, is_cut_only, mirror_shelf, peak_db
from .hosts.base import Preset
from .verify import verify


# Aim this far below 0 dBFS before quantizing, so rounding to the file's stored
# precision cannot push the composite back over. Inaudible; buys certainty.
_QUANTIZE_MARGIN_DB = -0.02


def _prepare(filters, host, freqs):
    """Fit to the host, quantize to the file format, and make it self-limiting.

    Order matters. Quantization happens before the headroom check, so what gets
    verified is what gets written -- rounding fc to 0.1 Hz and Q to 0.01 moves
    the composite peak slightly, and a preset certified at exactly 0 dBFS can
    land above it once written.
    """
    capability = host.capability
    fitted, report = fit_to_host(filters, capability, freqs)
    fitted = host.quantize(fitted)
    preamp = 0.0

    if peak_db(fitted, freqs) > 0:
        if capability.has_preamp:
            preamp = host.quantize_preamp(-peak_db(fitted, freqs))
        else:
            folded, residual = fold_preamp(fitted, freqs, ceiling_db=_QUANTIZE_MARGIN_DB)
            fitted = host.quantize(folded)
            if residual > 0.01 or peak_db(fitted, freqs) > 0:
                report["notes"].append(
                    f"still {max(residual, peak_db(fitted, freqs)):.2f} dB above 0 dBFS "
                    f"after folding the preamp into a shelf; reduce the largest boost "
                    f"or accept the clipping risk"
                )
    return fitted, preamp, report


def correction_preset(correction, host, name=None, freqs=None):
    """The base: this headphone, made accurate, and nothing else."""
    freqs = freqs or log_grid()
    filters = list(correction["filters"])
    name = name or correction["model"]

    fitted, preamp, fit_report = _prepare(filters, host, freqs)
    preset = Preset(
        name=name,
        filters=fitted,
        preamp_db=preamp,
        meta={
            "model": correction.get("model"),
            "source": correction.get("source"),
            "target": correction.get("target"),
            "origin": correction.get("origin"),
            "fit": fit_report,
        },
    )
    return preset, verify(preset, host.capability, reference=filters, freqs=freqs)


def overlay_preset(intent_filters, host, name, freqs=None):
    """A cut-only layer for a second EQ instance above a 0 dBFS base.

    Boost-shaped shelves are mirrored, which is exact. Boost-shaped bells are
    rejected: the cut-only equivalent of "lift one band" is "cut everything
    else", which no single band can express. Build those as a hot-swap instead.
    """
    freqs = freqs or log_grid()
    converted = []
    for f in intent_filters:
        if f.kind in GAINED and f.gain_db > 0:
            if f.kind in SHELVES:
                converted.append(mirror_shelf(f))
            else:
                raise ValueError(
                    f"{f} is a boost-shaped bell; it has no single-band cut-only "
                    f"equivalent. Use mode='hotswap' for this intent."
                )
        else:
            converted.append(f)

    fitted, report = fit_to_host(converted, host.capability, freqs)
    fitted = host.quantize(fitted)
    if not is_cut_only(fitted):
        raise ValueError(f"overlay {name!r} is not cut-only after fitting")

    preset = Preset(name=name, filters=fitted, meta={"kind": "overlay", "fit": report})
    return preset, verify(preset, host.capability, freqs=freqs)


def hotswap_preset(correction, intent_filters, host, name, freqs=None):
    """Correction and intent refitted together into one self-contained preset."""
    freqs = freqs or log_grid()
    combined = list(correction["filters"]) + list(intent_filters)
    fitted, preamp, fit_report = _prepare(combined, host, freqs)

    preset = Preset(
        name=name,
        filters=fitted,
        preamp_db=preamp,
        meta={
            "model": correction.get("model"),
            "source": correction.get("source"),
            "target": correction.get("target"),
            "kind": "hotswap",
            "fit": fit_report,
        },
    )
    return preset, verify(preset, host.capability, reference=combined, freqs=freqs)


def build_matrix(correction, intents: dict, host, mode: str = "overlay", base_name=None, freqs=None):
    """Build the whole family. Returns [(Preset, Report), ...] with the base first."""
    freqs = freqs or log_grid()
    if mode not in ("overlay", "hotswap"):
        raise ValueError(f"mode must be 'overlay' or 'hotswap', got {mode!r}")

    base_name = base_name or correction["model"]
    results = [correction_preset(correction, host, base_name, freqs)]

    for label, filters in intents.items():
        if mode == "overlay":
            results.append(overlay_preset(filters, host, f"{base_name} + {label}", freqs))
        else:
            results.append(hotswap_preset(correction, filters, host, f"{base_name} {label}", freqs))
    return results
