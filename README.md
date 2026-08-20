# Sonic Skills

Claude Code skills for making things sound good on purpose.

A preset factory, not a preset collection. It reads a published measurement,
subtracts it from a target, fits the result into whatever EQ you actually have,
and verifies the output before writing it. The numbers come out with the preset:
how faithful the fit is, and whether it can clip.

Currently one skill, `eq-factory`, for headphone and IEM listening presets.

## Install

```
/plugin marketplace add tohuw/sonicskills
/plugin install sonicskills@sonicskills
```

Or clone it and point Claude Code at the directory.

## Use

Ask for what you want -- "build me an EQ preset for my HD 660S in Equalizer APO",
"I want a bit more sub-bass without it clipping", "add support for SoundSource".
The skill loads itself.

The tooling is also a plain CLI with no dependencies beyond Python itself.
Tested on **3.9.13 and 3.14** -- full suite green on both, and both produce
byte-identical preset files from the same inputs:

```bash
cd skills/eq-factory/scripts

python eqfactory.py hosts                      # supported EQs and their real limits
python eqfactory.py intents                    # available taste layers
python eqfactory.py search "lcd-x"             # find a headphone
python eqfactory.py tax --headphone "Audeze LCD-X (2021)" --intents sub+3,air+2
python eqfactory.py build --headphone "Audeze LCD-X (2021)" --host elgato-eq \
       --intents sub+3 --mode hotswap --out ./presets
python eqfactory.py verify ./presets/Foo.xml --host elgato-eq --curve
```

## What it does that a preset download does not

**Fits to your host's real constraints.** A published correction is typically
10 biquads. If your EQ has 8 bands, something has to give, and the honest way to
decide what is to compute both composite responses and measure the error. The
LCD-X correction fits into Elgato's 8 bands at 0.26 dB RMS -- reported, not
assumed.

**Cannot clip.** Corrections want bass boost, so their composite response peaks
above 0 dBFS and will hard-clip the output on loud masters. The check runs on the
filters as the file stores them, rounded, so the guarantee covers the artifact
rather than the model that produced it. Hosts with a preamp
get one set. Hosts without one get the required attenuation folded into the
filters themselves, using the fact that a low shelf at `+G` and a high shelf at
`-G` are the same curve offset by a constant. Every preset reports its composite
peak.

**Separates correction from taste.** "This headphone, made accurate" and "I like
more sub-bass than the target" are different things and stay separate, so the
second is undoable and portable to the next pair of headphones.

**Knows what each approach costs.** Stacking a taste layer on a base that already
peaks at 0 dBFS means the layer can only cut, so it spends its full magnitude in
loudness. Refitting the same intent into a self-contained preset costs only what
it pushes the peak higher. `eqfactory tax` prints the difference in dB before you
choose.

## Supported hosts

| Host | Bands | Preamp | Notes |
|---|---|---|---|
| `generic-peq` | unlimited | yes | AutoEq text. Equalizer APO, Peace, Poweramp, Wavelet, most PEQs. Also the interchange format. |
| `elgato-eq` | 8 | no | Elgato EQ in Wave Link. Format reverse-engineered, then confirmed against the plugin UI. |

Adding one is a capability declaration plus `dumps`/`loads`. See
`skills/eq-factory/references/hosts.md` for the procedure, including how to work
out an undocumented preset format and, more importantly, how to confirm you got
it right.

## Roadmap

- macOS hosts: SoundSource, and whatever else is worth targeting there
- More measurement sources and targets beyond AutoEq/Harman
- Compressor settings for the problems EQ genuinely cannot solve

## Tests

```bash
python tests/run_all.py
```

No network, no dependencies. 106 checks across three suites: the library
(`test_eqkit.py`), the measurement-database client with the network stubbed
(`test_sources.py`), and the CLI including its exit codes (`test_cli.py`).

## License

MIT.
