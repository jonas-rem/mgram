# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram import MgramError

LANES = "lane a : A\nzone z : Zone {\n  human p : Person\n  lane b : B\n}\nlane c : C\n"


def render(body, head="ceremony\n"):
    return mgram.render(head + body)


def checks(body):
    return [f.check for f in render(body).findings]


def test_zone_frames_its_lanes_and_keeps_neighbours_apart():
    d = render(LANES + "msg a -> p : Key\nmsg p -> b : Key\nmsg b -> c : Token\n")
    assert d.findings == []
    xs = {l.el.id: l.x for l in d.layout.lanes}
    assert list(xs) == ["a", "p", "b", "c"] and xs["a"] < xs["p"] < xs["b"] < xs["c"]
    (g, ix), = d.layout.zones
    assert g.id == "z" and ix == [1, 2]
    assert d.svg.count('class="boundary"') == 1 and d.layout.need


def test_checks():
    assert checks(LANES + "msg a -> p\nmsg p -> b : send\nmsg b -> c : Token\n") == \
        ["message-label", "message-verb"]
    assert checks("lane a\nzone {\n  lane b\n}\nmsg a -> b : Key\n") == ["zone-label"]
    assert checks("lane a\nlane b\nlane c\nmsg a -> b : Key\n") == ["unused"]
    many = "".join(f"msg a -> b : Key {i}\n" for i in range(16))
    assert checks("lane a\nlane b\n" + many) == ["messages"]


@pytest.mark.parametrize("body, text", [
    ("lane a\nzone y {\n  zone z {\n    lane b\n  }\n}\nmsg a -> b : K\n", "do not nest"),
    ("lane a\nzone z {\n  lane b\n  msg a -> b : K\n}\n", "lanes only"),
    ("lane a\nmsg a -> a : K\n", "one lane"),
    ("note over=a : x\n", "needs a lane"),
    ("lane a\nlane b\ncall a -> b : K\n", "call"),
])
def test_errors(body, text):
    with pytest.raises(MgramError, match=text):
        render(body)


def test_example_is_clean():
    assert mgram.render(mgram.registry.get("ceremony").example).findings == []
