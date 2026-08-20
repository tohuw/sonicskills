"""Verification. Nothing ships without passing through here.

The failure modes this catches are the ones you cannot hear as errors -- a
preset that clips only on bass-heavy masters, a Q the host silently clamped, a
fit that lost 3 dB somewhere above 8 kHz. All of them sound like "a different
voicing" rather than "a bug", which is exactly why they need measuring.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .biquad import GAINED, log_grid, magnitude_db
from .fit import fit_error
from .headroom import peak_db


@dataclass
class Report:
    name: str
    host: str
    bands: int
    peak_db: float
    clips: bool
    preamp_db: float = 0.0
    max_error_db: float | None = None
    rms_error_db: float | None = None
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def __str__(self) -> str:
        status = "OK" if self.ok else "FAIL"
        lines = [f"[{status}] {self.name} -> {self.host}"]
        lines.append(f"  bands {self.bands}, composite peak {self.peak_db:+.2f} dBFS")
        if self.preamp_db:
            lines.append(f"  preamp {self.preamp_db:+.2f} dB")
        if self.max_error_db is not None:
            lines.append(
                f"  fit vs reference: max {self.max_error_db:.2f} dB, "
                f"rms {self.rms_error_db:.2f} dB"
            )
        for problem in self.problems:
            lines.append(f"  PROBLEM: {problem}")
        for warning in self.warnings:
            lines.append(f"  warning: {warning}")
        return "\n".join(lines)


def verify(
    preset,
    capability,
    reference=None,
    freqs: list[float] | None = None,
    peak_ceiling_db: float = 0.0,
) -> Report:
    """Check one preset against a host's real constraints."""
    freqs = freqs or log_grid()
    filters = preset.filters

    report = Report(
        name=preset.name,
        host=capability.name,
        bands=len(filters),
        peak_db=peak_db(filters, freqs) + preset.preamp_db,
        clips=False,
        preamp_db=preset.preamp_db,
    )

    if capability.bands is not None and len(filters) > capability.bands:
        report.problems.append(
            f"{len(filters)} filters but the host has {capability.bands} bands"
        )

    if preset.preamp_db and not capability.has_preamp:
        report.problems.append(
            "preset carries a preamp but the host has no preamp control; "
            "fold it in with headroom.fold_preamp()"
        )

    if report.peak_db > peak_ceiling_db + 1e-6:
        message = (
            f"composite peaks at {report.peak_db:+.2f} dBFS, above the "
            f"{peak_ceiling_db:+.1f} dBFS ceiling -- this WILL clip on loud masters"
        )
        report.clips = True
        if capability.has_preamp:
            report.problems.append(message + f"; set preamp to {-report.peak_db:.1f} dB")
        else:
            report.problems.append(message)

    lo_f, hi_f = capability.freq_range_hz
    lo_q, hi_q = capability.q_range
    lo_g, hi_g = capability.gain_range_db
    for f in filters:
        if f.kind not in capability.kinds:
            report.problems.append(f"{f}: host cannot represent a {f.kind}")
        if not lo_f <= f.fc <= hi_f:
            report.problems.append(f"{f}: fc outside {lo_f}-{hi_f} Hz")
        if not lo_q <= f.q <= hi_q:
            report.problems.append(f"{f}: Q outside {lo_q}-{hi_q}")
        if f.kind in GAINED and not lo_g <= f.gain_db <= hi_g:
            report.problems.append(f"{f}: gain outside {lo_g:+g}..{hi_g:+g} dB")
        if f.kind in GAINED and f.q > 6.0 and f.gain_db > 0:
            report.warnings.append(f"{f}: narrow boost, likely to ring")

    if reference is not None:
        max_err, rms_err = fit_error(filters, reference, freqs)
        report.max_error_db, report.rms_error_db = max_err, rms_err
        if max_err > 2.0:
            report.problems.append(f"fit error {max_err:.2f} dB is too large to ship")
        elif max_err > 1.0:
            report.warnings.append(f"fit error {max_err:.2f} dB; consider more bands")

    for caveat in capability.caveats:
        report.warnings.append(caveat)

    return report


def curve(preset, freqs: list[float] | None = None) -> list[tuple[float, float]]:
    """(frequency, dB) pairs for plotting or eyeballing a build."""
    freqs = freqs or log_grid(20, 20000, 60)
    return list(zip(freqs, magnitude_db(preset.filters, freqs)))
