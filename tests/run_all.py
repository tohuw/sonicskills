#!/usr/bin/env python3
"""Run every suite and report one tally.

    python tests/run_all.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import harness  # noqa: E402
import test_cli  # noqa: E402
import test_eqkit  # noqa: E402
import test_sources  # noqa: E402

for suite in (test_eqkit, test_sources, test_cli):
    print(f"--- {suite.__name__} ---\n")
    suite.run()

raise SystemExit(harness.summary())
