"""Elgato EQ (the equalizer effect bundled with Wave Link).

Format notes, since Elgato documents none of this:

* 8 fixed bands, always all 8 present in the file.
* `Filter Type` is an integer code. The mapping was read off the SVG resource
  names embedded in ElgatoEq.vst3 (BandPass, HighPass, HighShelf, LowPass,
  LowShelf) and cross-checked against the shipped "EposVox Wave:3" preset,
  where band 1 is a 60.7 Hz low cut (type 0) and band 8 a 17.9 kHz low pass
  (type 4).
* `Filter Gain` is a LINEAR amplitude ratio, not decibels. Unity is 1.0, which
  is what unused bands and the pass filters carry. dB = 20*log10(value).
  Inferred from file contents, then CONFIRMED against the plugin UI on
  2026-08-20: a band written as 2.162719 displays as 6.7 dB, and 20*log10 of
  that value is 6.700. The plugin also renders its graph on a +/-12 dB axis.
* `Filter Visible` controls whether the band shows a handle in the UI. Unused
  bands are written neutral and hidden.
* No preamp, no output gain. Use headroom.fold_preamp before emitting.

Presets live in:
  Windows  %USERPROFILE%\\Documents\\VST3 Presets\\Elgato\\EQ\\*.xml
  macOS    ~/Library/Audio/Presets/Elgato/Elgato EQ/*.xml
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

TYPE_CODES = {HIGHPASS: 0, LOWSHELF: 1, PEAK: 2, HIGHSHELF: 3, LOWPASS: 4}
CODE_TYPES = {v: k for k, v in TYPE_CODES.items()}

BANDS = 8
NEUTRAL = Filter(PEAK, 20.0, 0.0, 0.71)

CAPABILITY = Capability(
    id="elgato-eq",
    name="Elgato EQ",
    vendor="Elgato",
    platforms=("windows", "macos"),
    bands=BANDS,
    kinds=(HIGHPASS, LOWSHELF, PEAK, HIGHSHELF, LOWPASS),
    gain_encoding="linear",
    # The plugin's graph is drawn with a +/-12 dB vertical axis, so treat that as
    # the usable gain range. Q bounds remain undocumented and conservative.
    gain_range_db=(-12.0, 12.0),
    q_range=(0.1, 10.0),
    freq_range_hz=(20.0, 20000.0),
    has_preamp=False,
    preset_paths={
        "windows": r"%USERPROFILE%\Documents\VST3 Presets\Elgato\EQ",
        "macos": "~/Library/Audio/Presets/Elgato/Elgato EQ",
    },
    verified=True,
    caveats=(
        "Q range is not documented. Read back intact from the UI: 0.38, 1.86 "
        "and 6.00, so the usable span is at least that wide. The declared bounds "
        "below are wider than what has been confirmed -- values outside 0.38-6.00 "
        "may still be clamped. Corrections needing very wide bells (Q ~0.2) are "
        "the realistic case; check those against the UI.",
        "No preamp control. Presets must be self-limiting (composite peak <= 0 dBFS).",
    ),
    notes=(
        "Effects attach to Wave Link INPUT channels and apply to the monitor, "
        "stream and mic mixes alike. For music playback, put the EQ on the "
        "channel the player app is routed to, not the microphone channel."
    ),
)

_HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n\n<Preset>\n'
_PARAM = re.compile(
    r'<PARAM\s+id="Band (\d+) Filter (\w+)"\s+value="([-\d.eE+]+)"\s*/>'
)
_NAME = re.compile(r'<Info\s+Name="([^"]*)"(?:\s+Position="([-\d.]+)")?\s*/>')


def _gain_to_linear(db: float) -> float:
    return 10.0 ** (db / 20.0)


def _gain_to_db(linear: float) -> float:
    return 20.0 * math.log10(linear) if linear > 0 else -120.0


class ElgatoEQ(Host):
    capability = CAPABILITY

    def dumps(self, preset: Preset) -> str:
        if len(preset.filters) > BANDS:
            raise ValueError(f"{self.capability.name} has {BANDS} bands, got {len(preset.filters)}")
        if preset.preamp_db:
            raise ValueError(
                "Elgato EQ has no preamp. Fold it in with headroom.fold_preamp() "
                "before emitting, or the preset will clip."
            )

        used = len(preset.filters)
        bands = list(preset.filters) + [NEUTRAL] * (BANDS - used)
        position = int(preset.meta.get("position", 1))

        lines = [_HEADER, f'  <Info Name="{preset.name}" Position="{position}"/>\n', "  <Parameters>\n"]
        for i, f in enumerate(bands, start=1):
            gain = _gain_to_linear(f.gain_db if f.kind in GAINED else 0.0)
            lines += [
                f'    <PARAM id="Band {i} Filter Bypass" value="0.0"/>\n',
                f'    <PARAM id="Band {i} Filter Frequency" value="{f.fc:.1f}"/>\n',
                f'    <PARAM id="Band {i} Filter Gain" value="{gain:.6f}"/>\n',
                f'    <PARAM id="Band {i} Filter Quality" value="{f.q:.2f}"/>\n',
                f'    <PARAM id="Band {i} Filter Type" value="{float(TYPE_CODES[f.kind]):.1f}"/>\n',
                f'    <PARAM id="Band {i} Filter Visible" value="{1.0 if i <= used else 0.0}"/>\n',
            ]
        lines += ["  </Parameters>\n", "</Preset>\n"]
        return "".join(lines)

    def loads(self, text: str) -> Preset:
        name_match = _NAME.search(text)
        name = name_match.group(1) if name_match else "Untitled"

        raw: dict[int, dict[str, float]] = {}
        for band, key, value in _PARAM.findall(text):
            raw.setdefault(int(band), {})[key] = float(value)

        filters = []
        for index in sorted(raw):
            band = raw[index]
            if band.get("Visible", 1.0) < 0.5 or band.get("Bypass", 0.0) > 0.5:
                continue
            kind = CODE_TYPES[int(round(band["Type"]))]
            filters.append(
                Filter(
                    kind,
                    band["Frequency"],
                    _gain_to_db(band["Gain"]) if kind in GAINED else 0.0,
                    band["Quality"],
                )
            )
        # Position may be written as "2" or "2.0" depending on who wrote the file.
        meta = {"position": int(float(name_match.group(2)))} if name_match and name_match.group(2) else {}
        return Preset(name=name, filters=filters, meta=meta)

    def quantize(self, filters):
        """Match what dumps() writes: fc to 0.1 Hz, Q to 0.01, gain via the
        6-decimal linear ratio it is stored as."""
        out = []
        for f in filters:
            gain = f.gain_db
            if f.kind in GAINED:
                gain = _gain_to_db(round(_gain_to_linear(gain), 6))
            else:
                gain = 0.0
            out.append(Filter(f.kind, round(f.fc, 1), gain, round(f.q, 2)))
        return out

    def filename(self, preset: Preset) -> str:
        safe = re.sub(r"[^A-Za-z0-9._+-]+", "_", preset.name).strip("_")
        return f"{safe}.xml"
