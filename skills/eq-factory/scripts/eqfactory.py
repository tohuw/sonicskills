#!/usr/bin/env python3
"""eqfactory -- command line front end for eqkit.

    eqfactory hosts
    eqfactory intents
    eqfactory search lcd-x
    eqfactory tax    --headphone "Audeze LCD-X (2021)" --intents sub+3,air+2
    eqfactory build  --headphone "Audeze LCD-X (2021)" --host elgato-eq \\
                     --intents sub+3 --mode hotswap --out ./presets
    eqfactory verify ./presets/Foo.xml --host elgato-eq
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from eqkit import headroom, hosts, intents, matrix, sources, verify as verify_mod  # noqa: E402
from eqkit.biquad import log_grid  # noqa: E402


def cmd_hosts(args) -> int:
    for capability in hosts.capabilities():
        bands = "unlimited" if capability.bands is None else capability.bands
        print(f"{capability.id:<14} {capability.name}")
        print(f"  {bands} bands | gain stored as {capability.gain_encoding} | "
              f"preamp: {'yes' if capability.has_preamp else 'NO'} | "
              f"platforms: {', '.join(capability.platforms)}")
        print(f"  gain {capability.gain_range_db[0]:+g}..{capability.gain_range_db[1]:+g} dB | "
              f"Q {capability.q_range[0]}..{capability.q_range[1]} | "
              f"fc {capability.freq_range_hz[0]:g}..{capability.freq_range_hz[1]:g} Hz")
        for platform, path in capability.preset_paths.items():
            print(f"  presets ({platform}): {path}")
        for caveat in capability.caveats:
            print(f"  ! {caveat}")
        print()
    return 0


def cmd_intents(args) -> int:
    for intent in intents.INTENTS.values():
        lo, hi = intent.sane_range_db
        print(f"{intent.id:<12} {intent.label}  (default {intent.default_db:+g} dB, sane {lo:g}..{hi:g})")
        print(f"  {intent.description}")
        if intent.note:
            print(f"  note: {intent.note}")
        print()
    return 0


def cmd_search(args) -> int:
    found = sources.search(args.query, args.source, args.form)
    if not found:
        print(f"nothing matching {args.query!r} from {args.source}/{args.form}")
        return 1
    for name in found:
        print(name)
    return 0


def cmd_tax(args) -> int:
    correction = sources.fetch_correction(args.headphone, args.source, args.form)
    resolved = intents.resolve(args.intents.split(","))
    rows = headroom.tax_table(correction["filters"], resolved)
    print(f"{'intent':<14}{'overlay':>10}{'refit':>10}{'hotswap saves':>16}")
    for row in rows:
        print(f"{row['intent']:<14}{row['overlay_db']:>9.2f} dB{row['refit_db']:>7.2f} dB"
              f"{row['hotswap_saves_db']:>13.2f} dB")
    print("\nOverlay cost is loudness you give up permanently. Refit cost is what the "
          "same intent costs inside a hot-swapped base.")
    return 0


def cmd_build(args) -> int:
    correction = sources.fetch_correction(args.headphone, args.source, args.form)
    host = hosts.get(args.host)
    resolved = intents.resolve(args.intents.split(",")) if args.intents else {}
    freqs = log_grid()

    built = matrix.build_matrix(
        correction, resolved, host, mode=args.mode, base_name=args.name, freqs=freqs
    )

    os.makedirs(args.out, exist_ok=True)
    failed = 0
    for preset, report in built:
        print(report)
        if not report.ok:
            failed += 1
            print("  -> NOT WRITTEN\n")
            continue
        path = host.write(preset, args.out)
        print(f"  -> {path}\n")

    print(f"correction: {correction['source']} / {correction['target']}")
    print(f"origin:     {correction['origin']}")
    if failed:
        print(f"\n{failed} preset(s) failed verification and were not written.")
    return 1 if failed else 0


def cmd_verify(args) -> int:
    host = hosts.get(args.host)
    preset = host.read(args.path)
    report = verify_mod.verify(preset, host.capability)
    print(report)
    if args.curve:
        print("\n  freq      dB")
        for freq, db in verify_mod.curve(preset):
            print(f"  {freq:8.0f} {db:+7.2f}")
    return 0 if report.ok else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="eqfactory", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("hosts", help="list supported EQ hosts and their limits").set_defaults(func=cmd_hosts)
    sub.add_parser("intents", help="list taste layers").set_defaults(func=cmd_intents)

    common = dict(source=("--source", sources.DEFAULT_SOURCE), form=("--form", sources.DEFAULT_FORM))

    p = sub.add_parser("search", help="find a headphone in the measurement database")
    p.add_argument("query")
    p.add_argument(*[common["source"][0]], default=common["source"][1])
    p.add_argument(*[common["form"][0]], default=common["form"][1])
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("tax", help="compare overlay vs hot-swap cost for some intents")
    p.add_argument("--headphone", required=True)
    p.add_argument("--intents", required=True)
    p.add_argument("--source", default=sources.DEFAULT_SOURCE)
    p.add_argument("--form", default=sources.DEFAULT_FORM)
    p.set_defaults(func=cmd_tax)

    p = sub.add_parser("build", help="build a verified preset family")
    p.add_argument("--headphone", required=True)
    p.add_argument("--host", required=True)
    p.add_argument("--intents", default="")
    p.add_argument("--mode", choices=("overlay", "hotswap"), default="overlay")
    p.add_argument("--name", default=None, help="base preset name (defaults to the model)")
    p.add_argument("--out", default="./presets")
    p.add_argument("--source", default=sources.DEFAULT_SOURCE)
    p.add_argument("--form", default=sources.DEFAULT_FORM)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("verify", help="check an existing preset file")
    p.add_argument("path")
    p.add_argument("--host", required=True)
    p.add_argument("--curve", action="store_true", help="also print the response")
    p.set_defaults(func=cmd_verify)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
