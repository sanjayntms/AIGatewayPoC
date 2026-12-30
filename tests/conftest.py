"""Pytest configuration adding --mode (gateway | direct) option."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--mode",
        action="store",
        default="gateway",
        choices=["gateway", "direct"],
        help="Routing mode under test: 'gateway' (default) or 'direct'.",
    )


@pytest.fixture
def target_mode(request: pytest.FixtureRequest) -> str:
    return str(request.config.getoption("--mode"))
