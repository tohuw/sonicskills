"""Template for a new host. Copy, fill in, verify, then register in __init__.py.

Do NOT register a host until every field below is confirmed. The dangerous ones
are gain_encoding, the numeric ranges, and has_preamp: get any of them wrong and
the emitter still produces a file that loads cleanly and sounds wrong.

Verification checklist (see references/hosts.md for the full procedure):

  1. Save a preset from the host's own UI with distinctive values -- something
     like +6 dB at 1 kHz and -6 dB at 100 Hz, deliberately asymmetric so you can
     tell fields apart.
  2. Read the file. Match every number you typed to a field.
  3. Decide the gain encoding: a stored 2.0 for a +6 dB band means linear
     (20*log10(2) = 6.02); a stored 6.0 means dB. Unused or pass-filter bands
     carrying 1.0 rather than 0.0 is a strong linear tell.
  4. Round-trip: loads(dumps(preset)) must return the same filters.
  5. Emit a generated preset, load it in the host, and confirm the UI displays
     the dB values your build report predicted. This is the step that catches an
     encoding mistake, and nothing else does.
  6. If dumps() rounds anything -- and almost every format does -- override
     quantize(), and quantize_preamp() if the format stores a preamp, to match
     that rounding exactly. The factory quantizes before it verifies, so an
     unimplemented quantize() means the headroom guarantee gets checked against
     numbers the file does not actually contain.
"""

from __future__ import annotations

from ..biquad import HIGHSHELF, LOWSHELF, PEAK, Filter  # noqa: F401
from .base import Capability, Host, Preset

CAPABILITY = Capability(
    id="my-host",
    name="My Host EQ",
    vendor="Vendor",
    platforms=("macos",),
    bands=10,                      # None if unlimited
    kinds=(LOWSHELF, PEAK, HIGHSHELF),
    gain_encoding="db",            # "db" or "linear" -- VERIFY, do not assume
    gain_range_db=(-20.0, 20.0),
    q_range=(0.1, 10.0),
    freq_range_hz=(20.0, 20000.0),
    has_preamp=True,               # False forces self-limiting presets
    preset_paths={"macos": "~/Library/Preferences/..."},
    verified=False,                # flip to True only after the checklist above
    caveats=("Not yet verified against the real application.",),
    notes="",
)


class MyHost(Host):
    capability = CAPABILITY

    def dumps(self, preset: Preset) -> str:
        raise NotImplementedError

    def loads(self, text: str) -> Preset:
        raise NotImplementedError

    def quantize(self, filters):
        # Round to exactly what dumps() writes. The base class identity is only
        # correct for a format that stores full precision, which is rare.
        raise NotImplementedError

    def filename(self, preset: Preset) -> str:
        return f"{preset.name}.txt"
