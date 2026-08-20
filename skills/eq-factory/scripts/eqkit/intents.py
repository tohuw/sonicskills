"""Taste layers.

An intent is a deliberate departure from the correction: what you want on top
of "this headphone, made accurate". Intents are written boost-shaped -- positive
magnitude always means more of the named thing -- and the factory decides how to
realise them depending on whether it is building an overlay or a hot-swap base.

Deliberately not here:

* Dynamic range. "Quiet enough for late at night without losing dialogue" is a
  compressor, not an equalizer. No combination of filters does it, because the
  problem is level-dependent and filters are not. Reach for the host's
  compressor and set a low ratio with a slow release.
* Anything narrower than about Q 6. Narrow boosts fix a measurement artifact
  more often than they fix a headphone, and they ring.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .biquad import HIGHSHELF, LOWSHELF, PEAK, Filter


@dataclass(frozen=True)
class Intent:
    id: str
    label: str
    description: str
    kind: str
    fc: float
    q: float
    sign: int  # +1 if "more" means boost at fc, -1 if "more" means cut at fc
    default_db: float
    sane_range_db: tuple[float, float]
    note: str = ""

    def filters(self, db: float | None = None) -> list[Filter]:
        magnitude = self.default_db if db is None else db
        return [Filter(self.kind, self.fc, self.sign * magnitude, self.q)]

    def shelf_like(self) -> bool:
        return self.kind in (LOWSHELF, HIGHSHELF)


INTENTS: dict[str, Intent] = {
    "sub": Intent(
        "sub", "Sub-bass", "Deep bass below ~60 Hz, shelving in low enough to leave midbass alone",
        LOWSHELF, 60.0, 0.70, +1, 3.0, (1.0, 6.0),
        "Harman's own listener segmentation found ~15% of listeners prefer 3-6 dB "
        "more bass than the target, so this range is a documented taste, not a defect.",
    ),
    "bass": Intent(
        "bass", "Bass", "Whole bass region, corner around 105 Hz",
        LOWSHELF, 105.0, 0.70, +1, 2.0, (1.0, 5.0),
        "Wider reach than 'sub'. Above about +3 dB this starts to thicken the lower mids.",
    ),
    "warmth": Intent(
        "warmth", "Warmth", "Darker overall: pulls the top down rather than pushing the bottom up",
        HIGHSHELF, 3000.0, 0.70, -1, 2.0, (1.0, 5.0),
        "Cut-shaped already, so this one is free as an overlay.",
    ),
    "air": Intent(
        "air", "Air", "Top octave lift, above ~10 kHz",
        HIGHSHELF, 10000.0, 0.70, +1, 2.0, (1.0, 4.0),
        "Measurements above 10 kHz are rig-dependent and individual ear geometry "
        "dominates, so treat this as taste rather than correction.",
    ),
    "presence": Intent(
        "presence", "Presence", "Forward upper mids, vocals and lead instruments",
        PEAK, 2200.0, 1.00, +1, 2.0, (1.0, 4.0),
        "The most fatiguing direction to push. Small amounts only.",
    ),
    "dialogue": Intent(
        "dialogue", "Dialogue", "Speech intelligibility lift for film and TV",
        PEAK, 1800.0, 0.80, +1, 3.0, (1.0, 5.0),
        "Usually the wrong tool: if dialogue disappears under action, the problem "
        "is dynamic range and a compressor fixes it properly.",
    ),
    "desibilance": Intent(
        "desibilance", "De-harsh", "Tames the 3-4 kHz glare some recordings have",
        PEAK, 3200.0, 1.20, -1, 2.0, (1.0, 4.0),
        "Cut-shaped, so free as an overlay. Fights the correction on headphones "
        "that are already recessed here -- check the correction first.",
    ),
}


_SPEC = re.compile(r"^([a-z-]+)\s*([+-]\s*[\d.]+)?$", re.I)


def parse_spec(spec: str) -> tuple[Intent, float]:
    """Parse 'sub+3', 'air-1.5', or bare 'warmth' (uses the default magnitude)."""
    match = _SPEC.match(spec.strip())
    if not match:
        raise ValueError(f"cannot parse intent spec {spec!r}; expected e.g. 'sub+3'")
    name = match.group(1).lower()
    if name not in INTENTS:
        raise ValueError(f"unknown intent {name!r}; known: {', '.join(sorted(INTENTS))}")
    intent = INTENTS[name]
    db = intent.default_db if not match.group(2) else float(match.group(2).replace(" ", ""))
    return intent, db


def resolve(specs) -> dict[str, list[Filter]]:
    """['sub+3', 'air+2'] -> {'sub+3': [Filter...], 'air+2': [Filter...]}"""
    out = {}
    for spec in specs:
        intent, db = parse_spec(spec)
        label = f"{intent.id}{db:+g}"
        out[label] = intent.filters(db)
    return out
