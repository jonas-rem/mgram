import pytest


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true", help="rewrite tests/golden/*.svg")


@pytest.fixture
def update_golden(request):
    return request.config.getoption("--update-golden")
