#!/usr/bin/env python3
"""Self-tests. Run with: python tests/test_eqkit.py

No network, no dependencies. The LCD-X correction is embedded as a fixture so
the suite is reproducible offline and pins the numbers the skill documents.
"""

from __future__ import annotations

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "eq-factory", "scripts"))

from eqkit import fit, headroom, hosts, intents, matrix, verify  # noqa: E402
from eqkit.biquad import (  # noqa: E402
    HIGHSHELF,
    LOWSHELF,
    PEAK,
    Filter,
    log_grid,
    magnitude_db,
)
from eqkit.hosts.base import Preset  # noqa: E402

# AutoEq / oratory1990 -> Harman over-ear 2018, fetched 2026-08.
LCD_X_2021 = {
    "model": "Audeze LCD-X (2021)",
    "source": "oratory1990",
    "form": "over-ear",
    "target": "harman-over-ear-2018",
    "origin": "fixture",
    "preamp_db": -6.6,
    "filters": [
        Filter(LOWSHELF, 105.0, 6.0, 0.70),
        Filter(PEAK, 771.0, -2.3, 1.95),
        Filter(PEAK, 3763.0, 6.7, 1.86),
        Filter(PEAK, 121.0, -3.4, 0.22),
        Filter(PEAK, 8942.0, 2.0, 2.46),
        Filter(HIGHSHELF, 10000.0, -4.9, 0.70),
        Filter(PEAK, 59.0, -0.6, 1.38),
        Filter(PEAK, 108.0, 0.6, 1.44),
        Filter(PEAK, 1919.0, 1.5, 4.66),
        Filter(PEAK, 5625.0, -1.4, 6.00),
    ],
}

PASSED = []
FAILED = []


def check(name, condition, detail=""):
    (PASSED if condition else FAILED).append(name)
    print(f"  {'ok  ' if condition else 'FAIL'} {name}{'  ' + detail if detail else ''}")


def test_shelf_identity():
    """lowshelf(fc,+G) - G == highshelf(fc,-G), exactly.

    The whole no-preamp strategy rests on this, so it gets swept rather than
    spot-checked.
    """
    print("shelf mirror identity")
    grid = log_grid(5, 24000, 600)
    worst = 0.0
    for gain in (1.0, 3.0, 6.0, 6.6, 9.0, 12.0):
        for fc in (40, 60, 105, 300, 1000, 5000, 12000):
            for q in (0.3, 0.5, 0.7071, 1.0, 1.5, 2.0):
                low = magnitude_db([Filter(LOWSHELF, fc, gain, q)], grid)
                high = magnitude_db([Filter(HIGHSHELF, fc, -gain, q)], grid)
                worst = max(worst, max(abs((a - gain) - b) for a, b in zip(low, high)))
    check("identity holds across gain/fc/Q sweep", worst < 1e-6, f"max deviation {worst:.2e} dB")


def test_magnitude_sanity():
    print("biquad magnitudes")
    grid = log_grid()
    peak = Filter(PEAK, 1000.0, 6.0, 1.0)
    at_fc = magnitude_db([peak], [1000.0])[0]
    check("peak filter hits its gain at fc", abs(at_fc - 6.0) < 0.05, f"{at_fc:+.3f} dB")

    shelf = Filter(LOWSHELF, 100.0, 6.0, 0.7071)
    low = magnitude_db([shelf], [10.0])[0]
    high = magnitude_db([shelf], [10000.0])[0]
    check("low shelf asymptotes", abs(low - 6.0) < 0.15 and abs(high) < 0.05,
          f"{low:+.2f} dB low, {high:+.2f} dB high")

    stacked = magnitude_db([peak, peak], [1000.0])[0]
    check("cascading adds in dB", abs(stacked - 12.0) < 0.1, f"{stacked:+.2f} dB")

    forward = magnitude_db([peak, shelf], grid)
    reverse = magnitude_db([shelf, peak], grid)
    check("order does not matter", max(abs(a - b) for a, b in zip(forward, reverse)) < 1e-9)


def test_headroom():
    print("headroom")
    base = LCD_X_2021["filters"]
    peak = headroom.peak_db(base)
    check("published preamp matches computed peak", abs(peak - 6.6) < 0.15,
          f"peak {peak:+.2f} dB vs published -6.6 dB preamp")

    folded, residual = headroom.fold_preamp(base)
    check("folding removes the need for a preamp entirely", residual == 0.0,
          f"{residual:.2f} dB left over")
    check("folded set has the same band count", len(folded) == len(base))
    check("folded set cannot clip", headroom.peak_db(folded) <= 1e-6,
          f"peak {headroom.peak_db(folded):+.2f} dBFS")

    shape_before = magnitude_db(base)
    shape_after = magnitude_db(folded)
    diff = [a - b for a, b in zip(shape_after, shape_before)]
    offset = sum(diff) / len(diff)
    deviation = max(abs(d - offset) for d in diff)
    check("folding is nearly shape-neutral", deviation < 1.0,
          f"max shape deviation {deviation:.2f} dB (the deepen step, not the mirror)")


def test_elgato_roundtrip():
    print("elgato-eq format")
    host = hosts.get("elgato-eq")
    original = Preset(
        name="Round Trip",
        filters=[
            Filter(HIGHSHELF, 105.0, -6.6, 0.70),
            Filter(PEAK, 3763.0, 6.7, 1.86),
            Filter(LOWSHELF, 60.0, -3.0, 0.53),
        ],
    )
    restored = host.loads(host.dumps(original))
    check("name survives", restored.name == original.name)
    check("band count survives", len(restored.filters) == 3, f"got {len(restored.filters)}")
    worst = 0.0
    for a, b in zip(original.filters, restored.filters):
        check(f"kind {a.kind}", a.kind == b.kind)
        worst = max(worst, abs(a.fc - b.fc), abs(a.gain_db - b.gain_db), abs(a.q - b.q))
    check("parameters survive linear gain encoding", worst < 0.01, f"max drift {worst:.4f}")

    xml = host.dumps(original)
    check("all 8 bands always written", xml.count("Filter Type") == 8)
    check("unused bands hidden", xml.count('Filter Visible" value="0.0"') == 5)


def test_generic_peq_roundtrip():
    print("generic-peq format")
    host = hosts.get("generic-peq")
    preset = Preset(name="x", filters=LCD_X_2021["filters"][:4], preamp_db=-6.6)
    restored = host.loads(host.dumps(preset))
    check("preamp survives", abs(restored.preamp_db + 6.6) < 0.01)
    check("filter count survives", len(restored.filters) == 4)
    check("kinds survive", [f.kind for f in restored.filters] == [f.kind for f in preset.filters])


def test_fit():
    print("fitting")
    grid = log_grid()
    reference = LCD_X_2021["filters"]
    pruned = fit.prune(reference, 8, grid)
    check("prune reaches the band budget", len(pruned) == 8)
    max_err, rms_err = fit.fit_error(pruned, reference, grid)
    check("8-band prune stays close", max_err < 1.5,
          f"max {max_err:.2f} dB, rms {rms_err:.2f} dB")


def test_build_elgato():
    print("end-to-end build for elgato-eq")
    host = hosts.get("elgato-eq")
    grid = log_grid()

    preset, report = matrix.correction_preset(LCD_X_2021, host, "LCD-X 2021", grid)
    print("   ", str(report).replace("\n", "\n    "))
    check("base verifies", report.ok)
    check("base fits in 8 bands", len(preset.filters) <= 8, f"{len(preset.filters)} bands")
    check("base cannot clip", report.peak_db <= 1e-6, f"peak {report.peak_db:+.2f} dBFS")
    check("base is faithful", report.max_error_db < 1.5, f"max error {report.max_error_db:.2f} dB")
    check("no preamp emitted for a host without one", preset.preamp_db == 0.0)

    resolved = intents.resolve(["sub+3"])
    overlay, overlay_report = matrix.overlay_preset(
        resolved["sub+3"], host, "Overlay sub+3", grid
    )
    check("overlay verifies", overlay_report.ok)
    check("overlay is cut-only", headroom.is_cut_only(overlay.filters))
    check("overlay is one band", len(overlay.filters) == 1)

    stacked = list(preset.filters) + list(overlay.filters)
    check("stack cannot clip", headroom.peak_db(stacked, grid) <= 0.01,
          f"peak {headroom.peak_db(stacked, grid):+.2f} dBFS")

    swapped, swap_report = matrix.hotswap_preset(LCD_X_2021, resolved["sub+3"], host, "sub+3", grid)
    check("hotswap verifies", swap_report.ok)
    check("hotswap cannot clip", swap_report.peak_db <= 1e-6, f"peak {swap_report.peak_db:+.2f} dBFS")

    stacked_curve = magnitude_db(stacked, grid)
    swapped_curve = magnitude_db(swapped.filters, grid)
    diff = [a - b for a, b in zip(stacked_curve, swapped_curve)]
    offset = sum(diff) / len(diff)
    deviation = max(abs(d - offset) for d in diff)
    check("overlay stack and hotswap agree on shape", deviation < 1.0,
          f"max deviation {deviation:.2f} dB, level differs by {offset:+.2f} dB")


def test_overlay_rejects_bell_boost():
    print("overlay guard rails")
    host = hosts.get("elgato-eq")
    try:
        matrix.overlay_preset(intents.resolve(["presence+3"])["presence+3"], host, "bad")
    except ValueError as exc:
        check("boost-shaped bell refused as an overlay", "hotswap" in str(exc).lower())
    else:
        check("boost-shaped bell refused as an overlay", False, "no error raised")


def test_tax_table():
    print("overlay vs hotswap tax")
    rows = headroom.tax_table(
        LCD_X_2021["filters"], intents.resolve(["sub+3", "air+3", "presence+3"])
    )
    by_intent = {r["intent"]: r for r in rows}
    check("overlay always costs the full magnitude",
          all(abs(r["overlay_db"] - 3.0) < 1e-9 for r in rows))
    check("refit never costs more than an overlay",
          all(r["refit_db"] <= r["overlay_db"] + 1e-9 for r in rows))
    check("hotswap saves more for intents away from the peak",
          by_intent["air+3"]["hotswap_saves_db"] > by_intent["sub+3"]["hotswap_saves_db"],
          f"air {by_intent['air+3']['hotswap_saves_db']:.2f} dB vs "
          f"sub {by_intent['sub+3']['hotswap_saves_db']:.2f} dB")


def test_verify_catches_problems():
    print("verifier")
    host = hosts.get("elgato-eq")
    clipping = Preset(name="clips", filters=[Filter(LOWSHELF, 105.0, 6.0, 0.7)])
    report = verify.verify(clipping, host.capability)
    check("clipping preset fails", not report.ok and report.clips)

    too_many = Preset(name="wide", filters=[Filter(PEAK, 100.0 * (i + 1), -1.0, 1.0) for i in range(9)])
    report = verify.verify(too_many, host.capability)
    check("over-budget preset fails", not report.ok)

    out_of_range = Preset(name="q", filters=[Filter(PEAK, 1000.0, -1.0, 25.0)])
    report = verify.verify(out_of_range, host.capability)
    check("out-of-range Q fails", not report.ok)


def main() -> int:
    for test in (
        test_shelf_identity,
        test_magnitude_sanity,
        test_headroom,
        test_elgato_roundtrip,
        test_generic_peq_roundtrip,
        test_fit,
        test_build_elgato,
        test_overlay_rejects_bell_boost,
        test_tax_table,
        test_verify_catches_problems,
    ):
        test()
        print()

    print(f"{len(PASSED)} passed, {len(FAILED)} failed")
    for name in FAILED:
        print(f"  FAILED: {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
