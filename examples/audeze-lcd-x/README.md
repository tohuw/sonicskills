# Audeze LCD-X (2021) for Elgato EQ

The worked example the factory was built from. Three self-contained presets for
Wave Link's Elgato EQ: the correction alone, plus two voicings.

## Rebuild

```bash
python ../../skills/eq-factory/scripts/eqfactory.py build \
    --headphone "Audeze LCD-X (2021)" \
    --host elgato-eq \
    --intents sub+3,warmth+2 \
    --mode hotswap \
    --name "LCD-X 2021" \
    --out .
```

`build-report.txt` is that command's output, kept so the numbers are auditable
without rerunning it.

## What the numbers say

| Preset | Bands | Composite peak | Fit error (max / RMS) |
|---|---|---|---|
| `LCD-X_2021.xml` | 8 | -0.02 dBFS | 0.60 / 0.27 dB |
| `LCD-X_2021_sub+3.xml` | 8 | -1.14 dBFS | 0.65 / 0.32 dB |
| `LCD-X_2021_warmth+2.xml` | 8 | -0.88 dBFS | 0.65 / 0.35 dB |

Composite peak at or below 0 dBFS means the preset cannot clip the output, which
matters because the underlying correction wants a 6 dB bass shelf and the Elgato
EQ has no preamp control. Fit error is against the full 10-filter published
correction, measured across 800 log-spaced points.

These are measured on the filters *as stored in the file*, rounded to the
precision the format holds -- not on the unrounded model that produced them.

## Why the bass shelf reads as a treble cut

Band 1 is a *high shelf* at around 105 Hz with negative gain, not the low shelf
boost the published correction lists. Those are the same curve offset by a
constant, so the tonal balance is identical -- but written this way the composite
peaks at 0 dBFS instead of +6.6, and no preamp is needed. It costs loudness, not
tone. Turn the volume up.

## Installing

Copy the `.xml` files to:

- Windows: `%USERPROFILE%\Documents\VST3 Presets\Elgato\EQ\`
- macOS: `~/Library/Audio/Presets/Elgato/Elgato EQ/`

Then add Elgato EQ to the Wave Link *input* channel your music player is routed
to -- not the microphone channel -- and load the preset.

## Format confirmation

The Elgato preset format is undocumented, so the gain encoding was derived from
file contents rather than a spec, then checked against the plugin itself: the
3763 Hz band, written as `2.162719`, displays as **6.7 dB**. 20*log10(2.162719)
= 6.700, so gain is a linear amplitude ratio. Confirmed 2026-08-20 on Wave Link
3.2.9.
