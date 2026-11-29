# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path

import pytest

import mgram

ROOT = Path(__file__).parent.parent
GOLDEN = Path(__file__).parent / "golden"
EXAMPLES = sorted((ROOT / "examples").glob("*/*.mgram"))


def compare(name, svg, update):
    path = GOLDEN / name
    if update or not path.exists():
        path.write_text(svg, encoding="utf-8")
        if not update:
            pytest.fail(f"{path} did not exist and was written; review and rerun")
    assert svg == path.read_text(encoding="utf-8"), f"{name} differs; run pytest --update-golden and review the diff"


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_example(path, update_golden):
    d = mgram.render(path.read_text(encoding="utf-8"), title=path.stem, base=path.parent)
    assert [str(f) for f in d.findings] == []
    compare(f"{path.parent.name}-{path.stem}.svg", d.svg, update_golden)


@pytest.mark.parametrize("name", sorted(mgram.diagram_types()))
def test_catalog(name, update_golden):
    compare(f"{name}-catalog.svg", mgram.catalog(name).svg, update_golden)
