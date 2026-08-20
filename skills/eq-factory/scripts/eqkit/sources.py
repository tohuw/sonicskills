"""Published corrections.

Right now this means AutoEq, which mirrors measurements from several measurers
and publishes a fitted parametric EQ per headphone per target. A correction is
always (measurement, target) -- neither half is meaningful alone, so the source
and target are recorded in the result and should end up in the preset metadata.

Network access is required for a fresh fetch; results are cached under
~/.cache/eqkit so repeat builds are offline and reproducible.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

from .hosts.generic_peq import GenericPEQ

RAW = "https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master"
API = "https://api.github.com/repos/jaakkopasanen/AutoEq/contents"

DEFAULT_SOURCE = "oratory1990"
DEFAULT_FORM = "over-ear"

CACHE = os.path.join(os.path.expanduser("~"), ".cache", "eqkit")


def _cache_path(key: str) -> str:
    safe = urllib.parse.quote(key, safe="")
    return os.path.join(CACHE, safe)


def _fetch(url: str, cache_key: str | None = None, ttl_days: int = 30) -> str:
    if cache_key:
        path = _cache_path(cache_key)
        if os.path.exists(path):
            import time

            if (time.time() - os.path.getmtime(path)) < ttl_days * 86400:
                with open(path, encoding="utf-8") as fh:
                    return fh.read()

    request = urllib.request.Request(url, headers={"User-Agent": "eqkit"})
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8")

    if cache_key:
        os.makedirs(CACHE, exist_ok=True)
        with open(_cache_path(cache_key), "w", encoding="utf-8") as fh:
            fh.write(text)
    return text


def list_models(source: str = DEFAULT_SOURCE, form: str = DEFAULT_FORM) -> list[str]:
    """Every headphone this measurer has published a correction for."""
    key = f"index:{source}:{form}"
    payload = _fetch(f"{API}/results/{urllib.parse.quote(source)}/{form}", key)
    return sorted(entry["name"] for entry in json.loads(payload) if entry["type"] == "dir")


def search(query: str, source: str = DEFAULT_SOURCE, form: str = DEFAULT_FORM) -> list[str]:
    needle = query.lower()
    return [m for m in list_models(source, form) if needle in m.lower()]


def fetch_correction(
    model: str, source: str = DEFAULT_SOURCE, form: str = DEFAULT_FORM
) -> dict:
    """Return the published parametric correction for one headphone.

    The result carries provenance: which measurer, which target, which model
    string. Put it in the preset metadata -- six months later, "why is there a
    +6.7 dB bell at 3.7 kHz" needs an answer.
    """
    quoted = urllib.parse.quote(model)
    url = f"{RAW}/results/{urllib.parse.quote(source)}/{form}/{quoted}/{quoted}%20ParametricEQ.txt"
    text = _fetch(url, f"peq:{source}:{form}:{model}")
    preset = GenericPEQ().loads(text)
    return {
        "model": model,
        "source": source,
        "form": form,
        "target": "harman-over-ear-2018" if form == "over-ear" else "harman-in-ear-2019",
        "preamp_db": preset.preamp_db,
        "filters": preset.filters,
        "origin": url,
    }
