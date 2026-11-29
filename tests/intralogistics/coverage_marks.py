"""Markers about coverage for the tests of this directory that run whole simulations."""

from __future__ import annotations

import sys

import pytest

no_cover = pytest.mark.no_cover if sys.version_info < (3, 14) else pytest.mark.usefixtures("check_bundles")
"""Run the test with coverage paused (``no_cover`` of pytest-cov), on the interpreters whose coverage traces every line
with a tracer, which costs a world run five times its time (CPython 3.11 to 3.13). From CPython 3.14 coverage measures
with ``sys.monitoring``, which costs little, and pausing it does not work in a whole run: starting it again hangs when
an earlier test of the run has left an audit hook of the library installed (``tests/execution/test_imports.py`` runs the
child's bootstrap in this process), so there the tests are traced. Where it is not paused the mark changes nothing (the
fixture it names is autouse), since a mark without arguments is warned about."""
