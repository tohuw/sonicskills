"""Minimal shared test harness.

Deliberately not pytest: the whole point of this project is that it runs with a
bare Python and nothing installed. A test suite that needs a dependency to run
is a test suite that stops being run.

Counters are module-level, so every suite importing this accumulates into the
same tally and `run_all.py` gets one number at the end.
"""

from __future__ import annotations

import os
import sys

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> bool:
    (PASSED if condition else FAILED).append(name)
    print(f"  {'ok  ' if condition else 'FAIL'} {name}{'  ' + detail if detail else ''}")
    return bool(condition)


def section(title: str) -> None:
    print(title)


def summary() -> int:
    print(f"{len(PASSED)} passed, {len(FAILED)} failed")
    for name in FAILED:
        print(f"  FAILED: {name}")
    return 1 if FAILED else 0


def add_scripts_to_path() -> None:
    """Put the skill's scripts directory on sys.path, from anywhere."""
    here = os.path.dirname(os.path.abspath(__file__))
    scripts = os.path.join(here, "..", "skills", "eq-factory", "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)


def run_suite(module) -> None:
    """Run every test_* function a suite module defines, in definition order."""
    for name, value in vars(module).items():
        if name.startswith("test_") and callable(value):
            value()
            print()
