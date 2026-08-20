"""Host registry.

To add a host: write a module next to this one exposing CAPABILITY and a Host
subclass, then register it below. See TEMPLATE.py and references/hosts.md for
the procedure, including how to reverse-engineer an undocumented preset format.

Only register a host once its format has actually been verified by round-
tripping a real preset. An unverified emitter produces files that load without
error and sound wrong, which is the worst possible failure mode.
"""

from __future__ import annotations

from .base import Capability, Host, Preset  # noqa: F401
from .elgato_eq import ElgatoEQ
from .generic_peq import GenericPEQ

_HOSTS = {
    ElgatoEQ.capability.id: ElgatoEQ,
    GenericPEQ.capability.id: GenericPEQ,
}


def get(host_id: str) -> Host:
    try:
        return _HOSTS[host_id]()
    except KeyError:
        raise KeyError(f"unknown host {host_id!r}; known: {', '.join(sorted(_HOSTS))}") from None


def all_hosts() -> list[Host]:
    return [cls() for cls in _HOSTS.values()]


def capabilities() -> list[Capability]:
    return [cls.capability for cls in _HOSTS.values()]
