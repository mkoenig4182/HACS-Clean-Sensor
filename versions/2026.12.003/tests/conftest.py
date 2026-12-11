"""Test configuration for the Clean Sensor integration."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components for every test."""
    yield


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Lingering timer checks are not relevant for these tests."""
    return True


@pytest.fixture
def expected_lingering_tasks() -> bool:
    """Lingering task checks are not relevant for these tests."""
    return True
