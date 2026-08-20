# Physics and math

## Biquads

Every parametric EQ band is a second-order IIR section -- a biquad. The RBJ
Audio EQ Cookbook formulas are the de facto standard, implemented in
`eqkit/biquad.py`. Practically every consumer and pro EQ uses them, which is why
a filter list ported between applications sounds the same in both.

A biquad is defined by kind, centre or corner frequency, gain, and Q. Q sets how
wide the affected region is: higher Q is narrower. For shelves, Q sets the
steepness of the transition rather than a width.

Cascading filters multiplies their transfer functions, which is **addition in
decibels**. Two consequences fall straight out:

- The response of a stack is the sum of the individual curves. You can reason
  about a whole preset on paper.
- Order does not matter. Filters are linear and time-invariant, so any
  permutation gives an identical result -- verified in the test suite.

That second point stops being true the moment a non-linear processor joins the
chain. A compressor placed before an EQ reacts to different energy than one
placed after, so its position is a real decision, not a free one.

## The mirror-shelf identity

    lowshelf(fc, +G, Q) - G  ==  highshelf(fc, -G, Q)

Exactly, not approximately -- the test suite sweeps gain, corner and Q and finds
agreement to under 1e-6 dB. A low shelf boosting by G below the corner, and a
high shelf cutting by G above it, are the same curve offset by a constant.

This is the whole trick behind supporting hosts with no preamp control. A
correction that wants +6 dB of bass would peak 6 dB above 0 dBFS and clip the
output device. Written the other way round -- cut everything above the corner by
6 dB -- the tonal balance is identical and the composite peak drops by exactly 6
dB. The preamp is free.

`headroom.fold_preamp` applies this. It mirrors boost-shaped shelves one at a
time, largest first, and stops as soon as the composite sits at or below 0 dBFS,
because every mirror spends loudness. If shelves alone are not enough it deepens
one past its mirrored value to swallow the remainder -- that step is not free,
and tilts the balance either side of the corner by however far it had to go
(typically a few tenths of a dB, reported in the fit error).

## Headroom

Inside a modern mixer, audio is floating point and cannot clip. Nothing goes
wrong until the signal reaches the DAC, where anything above 0 dBFS is hard
clipped. So the rule is about the composite, not any single band:

    peak of the summed response + preamp <= 0 dBFS

Modern masters routinely sit within a dB of full scale. A preset whose composite
peaks at +2 dB will clip on them and sound fine on everything else, which makes
it maddening to diagnose from a user report.

**The cut-only tax.** Once a base preset peaks at exactly 0 dBFS, a second stage
above it can only cut. Expressing "raise X by G" in cuts means lowering
everything else by G, so the intent costs G of loudness. Refitting the same
intent into the base instead only costs however much it pushes the composite peak
*higher than it already was* -- often close to nothing, when the intent sits well
below the existing peak. `headroom.tax_table` computes both for a real case.

## What EQ cannot do

- **It is not your ear.** Corrections come from a population-average target and
  an artificial pinna. Individual ear geometry dominates above about 8 kHz, so
  treat the top octave as taste rather than correction.
- **Minimum phase only.** Headphone driver resonances are overwhelmingly
  minimum-phase, so correcting magnitude corrects phase for free. Distortion,
  driver breakup, and the acoustic coupling to a particular head are untouched.
- **Not level-dependent.** "Quiet at night but dialogue still clear" is a
  compressor problem. No filter set solves it, because filters do not know how
  loud the signal is.
- **Narrow boosts ring.** A high-Q boost is usually correcting a measurement
  artifact rather than the headphone. `verify` warns above Q 6 with positive
  gain. Narrow *cuts* are safer and often genuinely useful.
