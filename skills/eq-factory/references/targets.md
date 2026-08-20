# Measurements and targets

## A correction is a subtraction

    correction = target - measurement

Neither half means anything alone. Record both in the preset metadata: six
months later, "why is there a +6.7 dB bell at 3.7 kHz in this file" needs an
answer, and the answer is always "because this measurer's rig saw a dip there
relative to this target".

## The measurement

Headphones are measured on an artificial ear -- an ear simulator with an
anthropometric silicone pinna reproducing the concha and both bends of the canal,
with a microphone where the eardrum would be. This matters because a headphone
does not radiate into free air; it couples into a cavity with a specific shape
and acoustic impedance. The same headphone on a bare microphone measures
completely differently.

Consequences worth telling users about:

- **A measurement is of one unit on one rig.** Unit-to-unit variation is usually
  small in the bass and larger in the treble.
- **Pad condition shifts the result by multiple dB.** Compressed or worn pads
  change seal and cavity depth. A correction drifts as pads age, and some of what
  gets attributed to a driver revision is really the pads.
- **Rigs are not interchangeable.** A correction derived on one rig against a
  target expressed on that rig cannot be mixed with a target from another.
  `sources.py` keeps source and target together for this reason.

## Why the target is not flat

A headphone measuring flat at the eardrum sounds thin and shouty. Your outer ear
and canal impose a large resonance around 2.5-4 kHz before sound reaches the
eardrum, and hearing is calibrated around that. A loudspeaker in a room produces
it naturally; a headphone measured at the eardrum has to contain it to sound
right.

The **Harman targets** (over-ear 2018, in-ear 2019) are the usual default, and
what AutoEq publishes against by default. They are empirical rather than
theoretical: Sean Olive's group at Harman had listeners adjust bass and treble on
a virtualised headphone, and the target is roughly where preferences converged --
a well-set-up loudspeaker in a good room, translated through the head-related
transfer function, then nudged by what people actually chose.

## Deviation is normal

Olive's listening tests found the population splits three ways:

| Segment | Share | Preference |
|---|---|---|
| Harman target as published | ~64% | Broad spectrum of listeners |
| Less bass | ~21% | 2-3 dB below target; skews older and female |
| More bass | ~15% | 3-6 dB above target below 300 Hz; skews younger and male |

So a user asking for more bass is not fighting the tuning -- they are very likely
in a documented segment. Numbers shift a little between Olive's published
retellings; treat them as approximate.

Practical upshot for this skill: **the correction and the taste layer are
different things**. Build the correction faithfully, then apply the deviation on
top as an explicit, named, measured intent. Do not quietly bake someone's bass
preference into what you call a correction -- they will not be able to undo it,
and it will be wrong for the next headphone.

## Sources

`eqkit/sources.py` reads AutoEq, which mirrors several measurers. oratory1990 is
the usual default for over-ear: careful methodology, large catalogue, published
against Harman. Other measurers in the same repo use different rigs and
sometimes different targets.

When no measurement exists for a model, say so. Do not substitute a sibling
model, and do not synthesise filters from reviews -- a plausible-sounding
invented correction is worse than no correction, because the user will trust it.
