#!/usr/bin/env python3
"""Tests for eqkit.sources -- the measurement-database client.

The network is stubbed, so these run offline and deterministically. What is
actually being tested is the part that breaks in practice: URL construction for
model names containing spaces and parentheses, and the cache doing its job.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.request

from harness import add_scripts_to_path, check, section

add_scripts_to_path()

from eqkit import sources  # noqa: E402
from eqkit.biquad import HIGHSHELF, LOWSHELF, PEAK  # noqa: E402

PARAMETRIC_EQ = """Preamp: -6.6 dB
Filter 1: ON LSC Fc 105 Hz Gain 6.0 dB Q 0.70
Filter 2: ON PK Fc 771 Hz Gain -2.3 dB Q 1.95
Filter 3: ON PK Fc 3763 Hz Gain 6.7 dB Q 1.86
Filter 4: ON HSC Fc 10000 Hz Gain -4.9 dB Q 0.70
Filter 5: OFF PK Fc 5000 Hz Gain 3.0 dB Q 1.00
"""

INDEX_JSON = json.dumps(
    [
        {"name": "Audeze LCD-X (2021)", "type": "dir"},
        {"name": "Audeze LCD-X (pre-2021)", "type": "dir"},
        {"name": "Sennheiser HD 600", "type": "dir"},
        {"name": "README.md", "type": "file"},
    ]
)


class _FakeResponse:
    def __init__(self, payload: str):
        self._payload = payload.encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHTTP:
    """Stands in for urllib.request.urlopen and records what was asked for."""

    def __init__(self):
        self.urls: list[str] = []

    def __call__(self, request, timeout=None):
        url = request.full_url if hasattr(request, "full_url") else str(request)
        self.urls.append(url)
        if "api.github.com" in url:
            return _FakeResponse(INDEX_JSON)
        if "ParametricEQ.txt" in url:
            return _FakeResponse(PARAMETRIC_EQ)
        raise AssertionError(f"unexpected URL requested: {url}")


class stubbed:
    """Context manager: fake network plus a throwaway cache directory."""

    def __enter__(self):
        self.http = FakeHTTP()
        self._real_urlopen = urllib.request.urlopen
        self._real_cache = sources.CACHE
        self.tmp = tempfile.mkdtemp(prefix="eqkit-test-")
        urllib.request.urlopen = self.http
        sources.CACHE = self.tmp
        return self

    def __exit__(self, *exc):
        urllib.request.urlopen = self._real_urlopen
        sources.CACHE = self._real_cache
        shutil.rmtree(self.tmp, ignore_errors=True)
        return False


def test_fetch_correction():
    section("sources.fetch_correction")
    with stubbed() as s:
        result = sources.fetch_correction("Audeze LCD-X (2021)")

    check("preamp parsed", abs(result["preamp_db"] + 6.6) < 1e-9, f"{result['preamp_db']} dB")
    check("disabled filters skipped", len(result["filters"]) == 4,
          f"got {len(result['filters'])} of 5 lines")
    kinds = [f.kind for f in result["filters"]]
    check("filter kinds decoded", kinds == [LOWSHELF, PEAK, PEAK, HIGHSHELF], f"{kinds}")

    first = result["filters"][0]
    check("first filter parameters", abs(first.fc - 105) < 1e-9 and abs(first.gain_db - 6.0) < 1e-9
          and abs(first.q - 0.70) < 1e-9, str(first))

    check("provenance recorded", result["model"] == "Audeze LCD-X (2021)"
          and result["source"] == "oratory1990"
          and result["target"] == "harman-over-ear-2018",
          f"{result['source']} / {result['target']}")

    url = s.http.urls[0]
    check("spaces percent-encoded in URL", "%20" in url and " " not in url)
    check("parentheses encoded in URL", "%28" in url and "%29" in url)
    check("URL points at the right file", url.endswith("ParametricEQ.txt"), url.rsplit("/", 1)[-1])


def test_in_ear_target_label():
    section("sources target labelling")
    with stubbed():
        result = sources.fetch_correction("Some IEM", form="in-ear")
    check("in-ear form selects the in-ear target",
          result["target"] == "harman-in-ear-2019", result["target"])


def test_cache():
    section("sources caching")
    with stubbed() as s:
        sources.fetch_correction("Audeze LCD-X (2021)")
        first_count = len(s.http.urls)
        sources.fetch_correction("Audeze LCD-X (2021)")
        check("second identical fetch is served from cache",
              len(s.http.urls) == first_count, f"{len(s.http.urls)} requests total")

        sources.fetch_correction("Sennheiser HD 600")
        check("a different model does hit the network",
              len(s.http.urls) == first_count + 1, f"{len(s.http.urls)} requests total")

        cached = os.listdir(s.tmp)
        check("cache files written", len(cached) == 2, f"{len(cached)} entries")

    with stubbed() as s:
        sources.fetch_correction("Audeze LCD-X (2021)")
        path = os.path.join(s.tmp, os.listdir(s.tmp)[0])
        os.utime(path, (0, 0))  # far past: older than the 30 day TTL
        sources.fetch_correction("Audeze LCD-X (2021)")
        check("a stale cache entry is refetched", len(s.http.urls) == 2,
              f"{len(s.http.urls)} requests")


def test_list_and_search():
    section("sources.list_models / search")
    with stubbed() as s:
        models = sources.list_models()
        check("directories listed", len(models) == 3, f"{len(models)} entries")
        check("plain files excluded", "README.md" not in models)
        check("results sorted", models == sorted(models))

        check("substring search", sources.search("lcd-x") == [
            "Audeze LCD-X (2021)", "Audeze LCD-X (pre-2021)"])
        check("search is case insensitive", sources.search("SENNHEISER") == ["Sennheiser HD 600"])
        check("no match returns empty", sources.search("grado") == [])
        check("index fetched once and cached", len([u for u in s.http.urls if "api.github" in u]) == 1)


def run():
    for test in (test_fetch_correction, test_in_ear_target_label, test_cache, test_list_and_search):
        test()
        print()


if __name__ == "__main__":
    import harness

    run()
    raise SystemExit(harness.summary())
