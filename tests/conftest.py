# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true", help="rewrite tests/golden/*.svg")
    parser.addoption("--fuzz", type=int, default=None, metavar="N",
                     help="random diagrams per type in tests/test_properties.py (default: a few)")


@pytest.fixture
def update_golden(request):
    return request.config.getoption("--update-golden")
