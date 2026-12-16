"""pytest-homeassistant-custom-component setup for the smoke test in tests_ha/."""

from pathlib import Path

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

_CC = str(Path(__file__).resolve().parents[1] / "custom_components")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request):
    if "recorder_mock" in request.fixturenames:
        request.getfixturevalue("recorder_mock")
    request.getfixturevalue("enable_custom_integrations")
    import custom_components

    if _CC not in custom_components.__path__:
        custom_components.__path__.append(_CC)
    yield
