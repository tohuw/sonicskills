---
name: eq-factory
description: Build measured, verified EQ presets for listening on a specific pair of headphones or IEMs, in whatever EQ the user actually has - Elgato EQ in Wave Link, Equalizer APO, Peace, or any parametric EQ that takes a filter list. Use when someone asks for an EQ preset, an EQ profile, headphone correction, a "make my headphones sound better" setup, wants more bass or air or warmth without wrecking the tuning, asks how to fit a published AutoEq/oratory1990/Harman correction into an EQ with too few bands, hits clipping or distortion after applying an EQ, or wants a family of switchable voicings for different listening moods. Also use when adding support for a new EQ application or plugin.
license: MIT
compatibility: Requires Python 3.9 or newer. No third-party packages. Verified on CPython 3.9.13 and 3.14.
---

# EQ factory

Build listening presets from measurements, not from guesses. A published
correction plus a stated intent plus a host's real constraints goes in; a
verified preset file comes out, along with the numbers that say how faithful it
is and whether it can clip.

**The tooling lives at `${CLAUDE_PLUGIN_ROOT}/skills/eq-factory/scripts/`.** Use
it rather than doing the arithmetic by hand -- every rule below is enforced in
code, and hand-computed filter sets are where the mistakes live.

## Method rules

These are not style preferences. Each one exists because breaking it produces a
preset that loads without error and sounds wrong, which is the failure mode you
cannot hear as a bug.

**1. Never invent a measurement.** A correction is only meaningful as
(measurement, target). Fetch a published one. If no measurement exists for the
user's model, say so -- do not interpolate from a sibling model, and do not
generate filters from reviews or from what a headphone is "known for".

**2. Never assume a host's preset format.** Gain is stored as decibels in some
applications and as a linear amplitude ratio in others. Confusing the two halves
or doubles every filter silently. Read an existing preset file from the host and
confirm the encoding before writing one. See `references/hosts.md`.

**3. Verify before shipping.** Compute the composite response of what you built,
compare it to the reference, and report max and RMS error in dB. `eqkit.verify`
does this and refuses presets that fail. Never describe a preset as done on the
strength of it sounding fine -- a half-strength correction of a real deficiency
also sounds better than nothing.

**4. A preset must not be able to clip.** Corrections want bass boost, so their
composite response peaks above 0 dBFS. On a host with a preamp, set it. On a
host without one, fold it in with the mirror-shelf identity (`headroom.fold_preamp`).
Report the resulting composite peak every time.

Quantize before verifying, never after. Preset files store rounded numbers, and
a guarantee checked against unrounded filters is a guarantee about something
other than the file. `Host.quantize` exists for this; `matrix._prepare` applies
it ahead of the headroom check.

**5. Overlays must be cut-only.** A base preset that peaks at 0 dBFS leaves no
room above it. Anything stacked on top must be all cuts. `matrix.overlay_preset`
refuses boost-shaped bells, because "lift one band" has no single-band cut-only
equivalent -- that intent needs a hot-swap.

**6. Say what you could not verify.** Inferred gain encodings, undocumented
parameter ranges, measurements of a different unit than the user owns. State the
uncertainty and give the user a concrete way to check it.

## Workflow

```bash
SCRIPTS=${CLAUDE_PLUGIN_ROOT}/skills/eq-factory/scripts

python $SCRIPTS/eqfactory.py hosts                     # what EQs are supported, and their limits
python $SCRIPTS/eqfactory.py intents                   # available taste layers
python $SCRIPTS/eqfactory.py search "hd 600"           # find the headphone in the database
python $SCRIPTS/eqfactory.py tax --headphone "..." --intents sub+3,air+2
python $SCRIPTS/eqfactory.py build --headphone "..." --host elgato-eq \
       --intents sub+3 --mode hotswap --out ./presets
python $SCRIPTS/eqfactory.py verify ./presets/Foo.xml --host elgato-eq --curve
```

1. **Identify the exact model.** Revisions matter: a headphone retuned mid-life
   needs a different correction, and the wrong one is audibly worse than none.
   Ask which revision, or give the user a way to tell.
2. **Search the database.** Confirm a measurement exists before promising output.
3. **Choose the mode.** Run `tax` first; it prints, in dB, what each intent costs
   as an overlay versus refitted into a hot-swapped base. See below.
4. **Build and verify.** Anything that fails verification is not written.
5. **Report the numbers.** Composite peak, fit error, and every caveat the host
   carries. Tell the user which single check would confirm the inferred parts.

## Overlay or hot-swap

Both are legitimate; they trade different things. The deciding question is where
the intent sits relative to the base's existing composite peak.

| Situation | Use | Why |
|---|---|---|
| Intent is cut-shaped (warmth, de-harshness) | overlay | Free -- costs no loudness at all |
| Intent reduces an existing correction filter | overlay | Also cut-shaped, one band |
| Intent lifts something far from the peak (air) | hot-swap | Overlay tax is nearly the full boost; a refit is nearly free |
| Intent changes a filter's Q or centre frequency | hot-swap | Overlays add curves; they cannot reshape one |
| User wants many combinations from few files | overlay | N intents give 2^N states from N+1 files |
| User wants one button per voicing | hot-swap | Self-contained, nothing to keep in sync |

The tax exists because layering, not switching, is what forces cut-only. A
hot-swapped *second stage* pays it too. Only folding everything into one instance
recovers the headroom.

## Reference material

Load these when the work actually needs them, not preemptively.

- `references/physics.md` -- biquads, the mirror-shelf identity, headroom math,
  what EQ can and cannot fix. Read before changing anything in `eqkit/biquad.py`
  or `eqkit/headroom.py`.
- `references/targets.md` -- where correction targets come from, listener
  preference segmentation, how much deviation is normal, and the limits of a
  population-average target. Read when a user wants something the target does not
  give them, or asks why not "flat".
- `references/hosts.md` -- the host capability model, and the procedure for
  reverse-engineering an undocumented preset format. Read before adding support
  for a new application.

## Adding a host

Copy `eqkit/hosts/TEMPLATE.py`, fill in the capability, implement `dumps`/`loads`,
verify with the checklist in that file, then register it in `eqkit/hosts/__init__.py`
and add a round-trip test. Do not register a host as `verified=True` until a
generated preset has been loaded in the real application and its displayed values
checked against the build report.

## Tests

```bash
python ${CLAUDE_PLUGIN_ROOT}/tests/run_all.py
```

No network, no dependencies. Three suites: the library, the measurement-database
client (network stubbed), and the CLI. Run it after touching anything in
`eqkit/` or `eqfactory.py`.
