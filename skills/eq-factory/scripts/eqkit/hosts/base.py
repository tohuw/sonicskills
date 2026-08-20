"""What a host EQ can and cannot do, and how it stores a preset.

Adding support for a new EQ means writing one Capability plus a Host subclass.
Nothing above this layer knows about any particular product.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..biquad import Filter


@dataclass(frozen=True)
class Capability:
    """Everything the factory needs to know about a target EQ.

    Getting any of these wrong silently produces a preset that sounds nothing
    like the design, so each one is worth verifying rather than assuming. In
    particular `gain_encoding`: some hosts store dB, some store a linear
    amplitude ratio, and mistaking one for the other halves or doubles every
    filter without ever throwing an error.
    """

    id: str
    name: str
    vendor: str
    platforms: tuple[str, ...]
    bands: int | None  # None means unlimited
    kinds: tuple[str, ...]
    gain_encoding: str  # "db" or "linear"
    gain_range_db: tuple[float, float]
    q_range: tuple[float, float]
    freq_range_hz: tuple[float, float]
    has_preamp: bool
    preset_paths: dict = field(default_factory=dict)
    verified: bool = False
    caveats: tuple[str, ...] = ()
    notes: str = ""


@dataclass
class Preset:
    name: str
    filters: list[Filter]
    preamp_db: float = 0.0
    meta: dict = field(default_factory=dict)


class Host:
    """Base class for a host EQ adapter."""

    capability: Capability

    def dumps(self, preset: Preset) -> str:
        raise NotImplementedError

    def loads(self, text: str) -> Preset:
        raise NotImplementedError

    def filename(self, preset: Preset) -> str:
        raise NotImplementedError

    # -- storage precision -------------------------------------------------
    # A preset file stores rounded numbers. Verifying the unrounded filters and
    # then writing rounded ones means the guarantee was checked against
    # something other than the artifact -- and "cannot clip" is exactly the
    # guarantee that must hold for the bytes on disk. Quantize first, verify
    # second. Override both in any host whose format rounds.

    def quantize(self, filters) -> list[Filter]:
        """Round filters to what this format can actually store."""
        return list(filters)

    def quantize_preamp(self, preamp_db: float) -> float:
        """Round a preamp value, always toward MORE attenuation.

        Rounding the other way silently gives back headroom the preset was
        relying on.
        """
        return preamp_db

    # -- convenience -------------------------------------------------------
    def write(self, preset: Preset, directory) -> str:
        import os

        path = os.path.join(directory, self.filename(preset))
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.dumps(preset))
        return path

    def read(self, path: str) -> Preset:
        with open(path, encoding="utf-8") as fh:
            return self.loads(fh.read())
