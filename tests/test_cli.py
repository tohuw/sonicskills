#!/usr/bin/env python3
"""Tests for the eqfactory CLI.

Exit codes are the contract here -- anything scripting this tool depends on a
non-zero exit when a preset fails verification, and on nothing being written in
that case. Those two are the tests that matter; the rest is wiring.

The measurement database is stubbed, so these run offline.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import tempfile

from harness import add_scripts_to_path, check, section

add_scripts_to_path()

import eqfactory  # noqa: E402
from eqkit import hosts, sources  # noqa: E402
from eqkit.biquad import HIGHSHELF, LOWSHELF, PEAK, Filter  # noqa: E402
from eqkit.hosts.base import Preset  # noqa: E402

CORRECTION = {
    "model": "Test Headphone",
    "source": "oratory1990",
    "form": "over-ear",
    "target": "harman-over-ear-2018",
    "origin": "fixture://test",
    "preamp_db": -6.6,
    "filters": [
        Filter(LOWSHELF, 105.0, 6.0, 0.70),
        Filter(PEAK, 771.0, -2.3, 1.95),
        Filter(PEAK, 3763.0, 6.7, 1.86),
        Filter(PEAK, 121.0, -3.4, 0.22),
        Filter(HIGHSHELF, 10000.0, -4.9, 0.70),
    ],
}

MODELS = ["Test Headphone", "Other Headphone"]


class stubbed:
    """Replace the network-backed source functions with fixtures."""

    def __enter__(self):
        self._fetch = sources.fetch_correction
        self._list = sources.list_models
        sources.fetch_correction = lambda model, source=None, form="over-ear": dict(
            CORRECTION, model=model
        )
        sources.list_models = lambda source=None, form=None: list(MODELS)
        return self

    def __exit__(self, *exc):
        sources.fetch_correction = self._fetch
        sources.list_models = self._list
        return False


def run_cli(argv):
    """Invoke the CLI in-process. Returns (exit_code, stdout)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = eqfactory.main(argv)
    return code, buffer.getvalue()


def test_informational_commands():
    section("eqfactory hosts / intents")
    code, out = run_cli(["hosts"])
    check("hosts exits 0", code == 0)
    check("hosts lists elgato-eq", "elgato-eq" in out)
    check("hosts lists generic-peq", "generic-peq" in out)
    check("hosts warns about the missing preamp", "preamp: NO" in out)
    check("hosts surfaces caveats", "!" in out)

    code, out = run_cli(["intents"])
    check("intents exits 0", code == 0)
    check("intents lists sub", "sub " in out)
    check("intents lists warmth", "warmth" in out)


def test_search():
    section("eqfactory search")
    with stubbed():
        code, out = run_cli(["search", "test"])
        check("a match exits 0", code == 0)
        check("the match is printed", "Test Headphone" in out)

        code, out = run_cli(["search", "nonexistent"])
        check("no match exits 1", code == 1, f"exit {code}")
        check("no match says so", "nothing matching" in out)


def test_tax():
    section("eqfactory tax")
    with stubbed():
        code, out = run_cli(["tax", "--headphone", "Test Headphone", "--intents", "sub+3,warmth+2"])
    check("tax exits 0", code == 0)
    check("a row per intent", "sub+3" in out and "warmth+2" in out)
    check("cut-shaped intent costs nothing as an overlay",
          any(line.startswith("warmth+2") and "0.00 dB" in line for line in out.splitlines()))


def test_build_writes_verified_presets():
    section("eqfactory build")
    out_dir = tempfile.mkdtemp(prefix="eqkit-cli-")
    try:
        with stubbed():
            code, out = run_cli([
                "build", "--headphone", "Test Headphone", "--host", "elgato-eq",
                "--intents", "sub+3", "--mode", "hotswap", "--name", "TH", "--out", out_dir,
            ])
        check("build exits 0", code == 0, f"exit {code}")

        written = sorted(os.listdir(out_dir))
        check("base and intent both written", len(written) == 2, f"{written}")
        check("provenance reported", "harman-over-ear-2018" in out and "fixture://test" in out)

        host = hosts.get("elgato-eq")
        for name in written:
            preset = host.read(os.path.join(out_dir, name))
            report = eqfactory.verify_mod.verify(preset, host.capability)
            check(f"{name} re-verifies after a round trip through disk", report.ok,
                  f"peak {report.peak_db:+.2f} dBFS, {len(preset.filters)} bands")
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_build_refuses_to_write_a_failing_preset():
    section("eqfactory build failure handling")
    out_dir = tempfile.mkdtemp(prefix="eqkit-cli-")
    impossible = dict(
        CORRECTION,
        # Nine filters for an eight band host, with no shelf to mirror for
        # headroom: this cannot be made to fit or to stay under 0 dBFS.
        filters=[Filter(PEAK, 100.0 * (i + 1), 9.0, 0.5) for i in range(9)],
    )
    try:
        real = sources.fetch_correction
        sources.fetch_correction = lambda model, source=None, form="over-ear": dict(
            impossible, model=model
        )
        code, out = run_cli([
            "build", "--headphone", "Impossible", "--host", "elgato-eq",
            "--out", out_dir, "--name", "Impossible",
        ])
        check("a failing build exits non-zero", code == 1, f"exit {code}")
        check("the failure is explained", "PROBLEM" in out)
        check("nothing is written", os.listdir(out_dir) == [], f"{os.listdir(out_dir)}")
        check("the report says it was not written", "NOT WRITTEN" in out)
    finally:
        sources.fetch_correction = real
        shutil.rmtree(out_dir, ignore_errors=True)


def test_verify_command():
    section("eqfactory verify")
    out_dir = tempfile.mkdtemp(prefix="eqkit-cli-")
    host = hosts.get("elgato-eq")
    try:
        good = Preset(name="Good", filters=[Filter(HIGHSHELF, 105.0, -6.0, 0.70)])
        good_path = host.write(good, out_dir)
        code, out = run_cli(["verify", good_path, "--host", "elgato-eq"])
        check("a sound preset exits 0", code == 0, f"exit {code}")
        check("verify reports OK", "[OK]" in out)

        code, out = run_cli(["verify", good_path, "--host", "elgato-eq", "--curve"])
        check("--curve prints the response", "freq" in out and code == 0)

        clipping = Preset(name="Clips", filters=[Filter(LOWSHELF, 105.0, 6.0, 0.70)])
        clip_path = host.write(clipping, out_dir)
        code, out = run_cli(["verify", clip_path, "--host", "elgato-eq"])
        check("a clipping preset exits 1", code == 1, f"exit {code}")
        check("verify says why", "WILL clip" in out)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_unknown_host_is_an_error():
    section("eqfactory error handling")
    try:
        run_cli(["verify", "nope.xml", "--host", "not-a-host"])
    except KeyError as exc:
        check("an unknown host names the known ones", "elgato-eq" in str(exc))
    else:
        check("an unknown host names the known ones", False, "no error raised")


def run():
    for test in (
        test_informational_commands,
        test_search,
        test_tax,
        test_build_writes_verified_presets,
        test_build_refuses_to_write_a_failing_preset,
        test_verify_command,
        test_unknown_host_is_an_error,
    ):
        test()
        print()


if __name__ == "__main__":
    import harness

    run()
    raise SystemExit(harness.summary())
