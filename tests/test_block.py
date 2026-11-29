# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import mgram

BUS = """\
block
block cpu : CPU
bus i2c : I2C
block a : A
block b : B
block c : C
link cpu -> i2c
link i2c -> a
link i2c -> b
link i2c -> c
"""


def render(src):
    return mgram.render(src)


def boxes(d):
    return {s.id: s.box for s in d.scene.elements}


def checks(d):
    return [f.check for f in d.findings]


def test_bus_spans_its_devices_and_they_hang_straight():
    d = render(BUS)
    assert checks(d) == []
    bx = boxes(d)
    bar = bx["i2c"]
    for v in "abc":
        assert bar[0] <= bx[v][0] and bx[v][2] <= bar[2], f"{v} is not under the bus"
        assert bx[v][1] > bar[3]
    assert sum(len(w.pts) - 2 for w in d.scene.lines) == 0


def test_rail_tags_replace_lines():
    src = """\
block
source bat : Battery
rail v18 tags : 1V8
block a : A
block b : B
power bat -> v18
power v18 -> a
power v18 -> b
"""
    d = render(src)
    assert checks(d) == []
    assert len(d.scene.lines) == 1
    assert "1V8" in d.svg and "tag-power" in d.svg


def test_bar_with_two_lines_and_wrong_kind():
    d = render(BUS.replace("link i2c -> c\n", "").replace("link i2c -> b\n", "power i2c -> b\n"))
    assert "bar" in checks(d)
    d = render(BUS.replace("link i2c -> b\nlink i2c -> c\n", ""))
    assert "bar" in checks(d)


def test_rail_without_supply_and_bad_tag():
    d = render("block\nrail r tags : 1V8\nblock a : A\nblock b : B\nblock c : C\n"
               "power r -> a\npower r -> b\npower r -> c\n")
    assert "power-feed" in checks(d)
    d = render("block\nblock a : A\nbus x : X\npower a -> x tag\n")
    assert "tag" in checks(d)
