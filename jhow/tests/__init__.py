"""Unit tests for the Jhow Native Framework.

The suite runs with its own isolated home: it must never read the ``jhow-home/`` of whoever is
developing. With a real home configured, the presentation router calls the user's model on every
turn, and the tests that wait 2 seconds for a turn to finish start failing — they pass in CI only
because CI has no home. Isolating here makes local and CI behave the same.
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile

_TESTS_HOME = tempfile.mkdtemp(prefix="jhow-tests-home-")
atexit.register(shutil.rmtree, _TESTS_HOME, ignore_errors=True)
# Set, not setdefault: a developer's own JHOW_HOME must not leak into the tests.
os.environ["JHOW_HOME"] = _TESTS_HOME
