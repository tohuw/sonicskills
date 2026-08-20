"""The plain-text parametric EQ format used by AutoEq, Equalizer APO, Peace,
Poweramp, Wavelet, and most PEQ implementations that accept a pasted list.

    Preamp: -6.6 dB
    Filter 1: ON LSC Fc 105 Hz Gain 6.0 dB Q 0.70
    Filter 2: ON PK Fc 771 Hz Gain -2.3 dB Q 1.95

Unlimited bands and a real preamp, so this host imposes no constraints. It is
also the format published corrections arrive in, which makes it the natural
interchange type: parse here, fit for whatever the real target host is.
"""

from __future__ import annotations

import math
import re

from ..biquad import (
    GAINED,
    HIGHPASS,
    HIGHSHELF,
    LOWPASS,
    LOWSHELF,
    PEAK,
    Filter,
)
from .base import Capability, Host, Preset

CODES = {LOWSHELF: "LSC", HIGHSHELF: "HSC", PEAK: "PK", HIGHPASS: "HPQ", LOWPASS: "LPQ"}
KINDS = {
    "LSC": LOWSHELF, "LS": LOWSHELF, "LOWSHELF": LOWSHELF,
    "HSC": HIGHSHELF, "HS": HIGHSHELF, "HIGHSHELF": HIGHSHELF,
    "PK": PEAK, "PEQ": PEAK, "BELL": PEAK,
    "HPQ": HIGHPASS, "HP": HIGHPASS,
    "LPQ": LOWPASS, "LP": LOWPASS,
}

CAPABILITY = Capability(
    id="generic-peq",
    name="Generic parametric EQ (AutoEq text)",
    vendor="-",
    platforms=("windows", "macos", "linux", "android"),
    bands=None,
    kinds=(HIGHPASS, LOWSHELF, PEAK, HIGHSHELF, LOWPASS),
    gain_encoding="db",
    gain_range_db=(-30.0, 30.0),
    q_range=(0.05, 20.0),
    freq_range_hz=(10.0, 24000.0),
    has_preamp=True,
    preset_paths={},
    verified=True,
    caveats=(
        "Consumers vary in how many filters they accept and whether they honour "
        "the Preamp line. Check the destination before assuming both.",
    ),
    notes="Interchange format. Published corrections are usually distributed this way.",
)

_PREAMP = re.compile(r"Preamp:\s*([-\d.]+)\s*dB", re.I)
_FILTER = re.compile(
    r"Filter\s+\d+:\s*(ON|OFF)\s+(\w+)\s+Fc\s+([\d.]+)\s*Hz"
    r"(?:\s+Gain\s+([-\d.]+)\s*dB)?(?:\s+Q\s+([\d.]+))?",
    re.I,
)


class GenericPEQ(Host):
    capability = CAPABILITY

    def dumps(self, preset: Preset) -> str:
        lines = [f"Preamp: {preset.preamp_db:.1f} dB"]
        for i, f in enumerate(preset.filters, start=1):
            code = CODES[f.kind]
            if f.kind in GAINED:
                lines.append(
                    f"Filter {i}: ON {code} Fc {f.fc:.0f} Hz "
                    f"Gain {f.gain_db:.1f} dB Q {f.q:.2f}"
                )
            else:
                lines.append(f"Filter {i}: ON {code} Fc {f.fc:.0f} Hz Q {f.q:.2f}")
        return "\n".join(lines) + "\n"

    def loads(self, text: str) -> Preset:
        preamp_match = _PREAMP.search(text)
        preamp = float(preamp_match.group(1)) if preamp_match else 0.0
        filters = []
        for state, code, fc, gain, q in _FILTER.findall(text):
            if state.upper() == "OFF":
                continue
            kind = KINDS.get(code.upper())
            if kind is None:
                continue
            filters.append(
                Filter(kind, float(fc), float(gain) if gain else 0.0, float(q) if q else 0.7071)
            )
        return Preset(name="Untitled", filters=filters, preamp_db=preamp)

    def quantize(self, filters):
        """Match what dumps() writes: fc to 1 Hz, gain to 0.1 dB, Q to 0.01."""
        return [
            Filter(f.kind, float(round(f.fc)), round(f.gain_db, 1), round(f.q, 2))
            for f in filters
        ]

    def quantize_preamp(self, preamp_db: float) -> float:
        # dumps() writes one decimal; floor so rounding never hands back headroom.
        return math.floor(preamp_db * 10.0) / 10.0

    def filename(self, preset: Preset) -> str:
        safe = re.sub(r"[^A-Za-z0-9._+-]+", "_", preset.name).strip("_")
        return f"{safe}.txt"
