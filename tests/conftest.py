"""Shared fixtures."""

from __future__ import annotations

import pytest

from swmmer import find_engine, find_output_lib


@pytest.fixture
def engine():
    """The bundled SWMM engine; a missing engine raises, so the test errors."""
    find_output_lib()
    return find_engine()
