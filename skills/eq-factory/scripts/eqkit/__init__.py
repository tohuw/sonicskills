"""eqkit -- build verified EQ presets for listening, from published corrections.

Standard library only, by design: a preset factory that needs a virtualenv to
run is a preset factory nobody runs.

    from eqkit import sources, intents, hosts, matrix

    correction = sources.fetch_correction("Audeze LCD-X (2021)")
    host = hosts.get("elgato-eq")
    built = matrix.build_matrix(correction, intents.resolve(["sub+3"]), host, mode="hotswap")
    for preset, report in built:
        assert report.ok, report
        host.write(preset, "./out")
"""

from . import biquad, fit, headroom, hosts, intents, matrix, sources, verify  # noqa: F401
from .biquad import Filter, log_grid, magnitude_db  # noqa: F401
from .hosts.base import Preset  # noqa: F401

__version__ = "0.1.0"
__all__ = [
    "Filter",
    "Preset",
    "biquad",
    "fit",
    "headroom",
    "hosts",
    "intents",
    "log_grid",
    "magnitude_db",
    "matrix",
    "sources",
    "verify",
]
