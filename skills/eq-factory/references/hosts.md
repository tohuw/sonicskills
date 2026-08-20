# Hosts

A host is whatever EQ the user actually has. The factory targets its real
constraints instead of assuming a generic parametric EQ, because the constraints
are what force the interesting decisions -- band budget, gain encoding, and
whether a preamp exists at all.

## The capability model

`eqkit/hosts/base.py` defines `Capability`. The fields that change the output:

| Field | Why it matters |
|---|---|
| `bands` | `None` for unlimited. A budget below the correction's filter count forces a fit, and the fit error has to be reported. |
| `kinds` | Not every host has shelves, or high/low pass. Filters of an unavailable kind are dropped with a note. |
| `gain_encoding` | `"db"` or `"linear"`. **The single most dangerous field.** |
| `gain_range_db`, `q_range`, `freq_range_hz` | Out-of-range values may be silently clamped by the host, producing a preset that does not match the design. |
| `has_preamp` | `False` forces self-limiting presets via the mirror-shelf identity. |
| `verified` | Whether a real preset has round-tripped and been checked in the application. |
| `caveats` | Surfaced in every verification report. Anything inferred rather than documented belongs here. |

A host must also implement `quantize` (and `quantize_preamp` if it has a preamp)
whenever its format rounds. Preset files store limited precision, and the factory
quantizes *before* verifying so that "cannot clip" is a statement about the bytes
on disk rather than about the model that produced them. A host that skips this
can emit a file that fails its own verification when read back.

## Shipped hosts

**`generic-peq`** -- the plain-text format used by AutoEq, Equalizer APO, Peace,
Poweramp, Wavelet and most PEQ implementations that take a pasted list.
Unlimited bands, real preamp, no constraints. This is also the interchange type:
published corrections arrive in it, so parse here and fit for the real target.

**`elgato-eq`** -- the equalizer bundled with Elgato Wave Link. 8 bands, no
preamp, gain stored as a linear amplitude ratio. Effects attach to Wave Link
*input* channels and apply to the monitor, stream and mic mixes alike, so for
music playback the EQ goes on the channel the player app is routed to, not the
microphone channel. Multiple instances can be stacked on one channel, which is
what makes the overlay pattern practical, and individual effects can be toggled
from a Stream Deck, which is what makes it fast.

Elgato documents none of the format. What is in `elgato_eq.py` was derived by
reading shipped presets and the SVG resource names inside the plugin binary, then
confirmed against the plugin UI: a band written as `2.162719` displays as 6.7 dB,
and 20*log10(2.162719) = 6.700. Q values of 0.38, 1.86 and 6.00 were read back
intact from the same preset. That is step 6 of the procedure below, and it is why
the gain encoding is no longer carried as a caveat.

What remains unconfirmed is only the *edges* of the Q range. The declared bounds
(0.1 to 10) are wider than anything tested, and the realistic case that would hit
a clamp is a correction calling for a very wide bell -- the LCD-X correction wants
Q 0.22 at 121 Hz, below anything yet read back.

## Adding a host

Copy `hosts/TEMPLATE.py`. The procedure that matters is the verification, not the
code:

1. **Save a preset from the host's own UI** with deliberately asymmetric values
   -- something like +6 dB at 1 kHz, -6 dB at 100 Hz, one shelf, one bell. Values
   you can tell apart at a glance.
2. **Read the file.** Match every number you typed to a field. Some hosts store
   normalised 0-1 parameters, some store real values, some store both.
3. **Determine the gain encoding.** A band you set to +6 dB stored as `2.0` is
   linear (20*log10(2) = 6.02 dB); stored as `6.0` it is decibels. A strong tell:
   if unused bands or pass filters carry `1.0` rather than `0.0`, the field is a
   linear ratio, because unity gain is 1.0 and 0.0 would be silence.
4. **Find the filter-type encoding.** Usually a small integer. Cross-check
   against a preset whose bands you can identify by frequency -- a 60 Hz low cut
   and an 18 kHz low pass pin down both ends.
5. **Round-trip in code.** `loads(dumps(preset))` must return the same filters.
   Add that as a test.
6. **Load a generated preset in the real application** and confirm the UI shows
   the dB values the build report predicted.

Step 6 is the one that catches an encoding mistake, and nothing else does. A
preset with every gain halved loads cleanly, shows no error, and sounds like a
milder version of the intended voicing -- which a listener will happily accept as
"the EQ working". Until step 6 is done, leave `verified=False` and put the
uncertainty in `caveats`.

## Undocumented formats

Useful places to look when a vendor documents nothing:

- Presets the application already shipped, and any the user has saved.
- Resource names inside the plugin or application binary. Filter-type icons are
  often named `LowShelf.svg`, `HighPass.svg` and so on, which gives the enum
  ordering directly.
- `strings`-style extraction over the binary for parameter identifiers.
- Whether the file is XML, JSON, plist, or a packed container. Some vendors
  encrypt or pack their manifests, in which case stop and say so rather than
  guessing.
