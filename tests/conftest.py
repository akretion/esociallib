"""Shared fixtures for the esociallib test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

SAMPLES = ROOT / "samples" / "v_s_01_03_00"


def sample_files() -> list[Path]:
    """Every event fixture, sorted by file name."""
    return sorted(SAMPLES.glob("*.xml"))


@pytest.fixture(scope="session")
def samples() -> list[Path]:
    return sample_files()
