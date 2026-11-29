# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Tests for the hydraulic diagram type."""
import pytest

import mgram
from mgram import MgramError


def messages(body):
    return [f.message for f in mgram.render("hydraulic\n" + body).findings]


def test_catalog_has_every_symbol():
    svg = mgram.catalog("hydraulic").svg
    for kind in mgram.get_type("hydraulic").elements:
        assert f">{kind}<" in svg


def test_pipe_against_flow_direction():
    w = messages("pump p at 2,2\npump q at 6,2\nvl p.in -> q.out")
    assert any("write pipes in flow direction" in x for x in w)


def test_valve_merge_reverses_flow():
    body = ("pump p at 2,2\npump q at 2,6\nvalve3 v at 6,2{}\npump r at 10,2\nvl p.out -> v.a\nvl q.out -> v.b\n"
            "vl v.ab -> r.in")
    assert any("write pipes in flow direction" in x for x in messages(body.format("")))
    assert not any("flow" in x for x in messages(body.format(" merge")))


@pytest.mark.parametrize("kind, y", [("combi", 1), ("hygiene", 3)])
def test_zirk_port(kind, y):
    body = f"{kind} k at 4,8{{}}\nconn z at 9,{y} rot=180\nzirk z.p -> k.zirk via 5,{y}"
    with pytest.raises(MgramError, match="no port 'zirk'"):
        messages(body.format(""))
    assert not any("zirk" in x for x in messages(body.format(" zirk")))


def test_expansion_on_return_tee():
    body = ("heatpump wp at 3,8 h=6\nufh f at 20,8 h=6\ntee j at 10,10\nexpansion m at 10,{}\n"
            "vl wp.vl -> f.vl\nrl f.rl -> j\n{}\nrl j -> wp.rl")
    assert messages(body.format(8, "rl m.p -> j")) == []
    assert messages(body.format("12 rot=180", "rl j -> m.p")) == []
    assert any("port p is not connected" in x for x in messages("expansion m at 2,2"))


def test_separator_flow_direction():
    body = "heatpump wp at 3,8 h=6\nufh f at 20,8 h=6\nseparator s at 14,10 mirror\nvl wp.vl -> f.vl\n{}"
    assert messages(body.format("rl f.rl -> s.in\nrl s.out -> wp.rl")) == []
    assert any("write pipes in flow direction" in x
               for x in messages(body.format("rl s.in -> f.rl\nrl wp.rl -> s.out")))


def test_wrong_pipe_kind_on_port():
    d = mgram.render("hydraulic\nheatpump wp at 2,4\nufh f at 10,4\nrl wp.vl -> f.vl\nrl f.rl -> wp.rl")
    f = next(f for f in d.findings if "expects a vl pipe" in f.message)
    assert (f.check, f.line) == ("pipe-kind", 4)


def test_unconnected_port():
    assert any("port out is not connected" in x for x in messages("pump p at 2,2"))


def test_pipe_through_component():
    d = mgram.render("hydraulic\nconn a at 0,4\nconn b at 10,4 rot=180\npump p at 5,4 rot=90\nvl a.p -> b.p")
    f = next(f for f in d.findings if f.check == "through")
    assert "runs through pump p near 0.2,4 -> 9.8,4" in f.message and f.line == 5 and "via" in f.fix


def test_t_junction_without_tee():
    w = messages("conn a at 0,4\nconn b at 10,4 rot=180\nconn c at 5,8 rot=270\nvl a.p -> b.p\nvl c.p -> b.p via 5,4")
    assert any("without a connection" in x or "on top of each other" in x for x in w)


def test_tee_checks():
    w = messages("conn a at 0,4\nconn b at 10,4 rot=180\ntee j at 5,4\nvl a.p -> j\nrl j -> b.p")
    assert "tee j joins different pipe kinds: rl, vl" in w
    assert "tee j joins fewer than three pipes" in w


def test_port_used_twice():
    w = messages("pump p at 2,2\nconn a at 0,2\nconn b at 0,6\nvl a.p -> p.in\nvl b.p -> p.in via 1,6 1,2")
    assert any(x.startswith("port p.in is used by") for x in w)


def test_sensor_off_pipe():
    w = messages("conn a at 0,4\nconn b at 10,4 rot=180\nvl a.p -> b.p\nsensor t at 5,6")
    assert any("sensor t at 5,6 is not on a pipe" in x for x in w)
    assert not any("sensor" in x for x in messages("conn a at 0,4\nconn b at 10,4 rot=180\nvl a.p -> b.p\n"
                                                    "sensor t at 5,4"))


def test_el_lines_end_on_heatpump_box():
    d = mgram.render("hydraulic\nheatpump wp at 3,5\nsensor t at 4,1 stem=0\nel t -> wp")
    assert d.layout.connections[0].pts[-1] == (4 * 20, 3 * 20)
    assert any("next to a pipe port" in x
               for x in messages("heatpump wp at 3,5\nsensor t at 8,4 stem=0 side=w\nel t -> wp"))


def test_hydraulic_pipe_needs_heatpump_port():
    with pytest.raises(MgramError, match="only el lines end on its edge"):
        mgram.render("hydraulic\nheatpump wp at 3,5\nconn c at 8,4 rot=180\nvl wp -> c.p")


@pytest.mark.parametrize("body, msg", [
    ("pump p at 1,1\npump p at 2,2", "already used"),
    ("pump p at 1,1\nvl p.x -> p.in", "no port 'x'"),
    ("pump p at 1,1\nel p.in -> p.el", "cannot connect"),
    ("pump p at 1,1\nvl p.out -> p.el", "vl cannot connect to electrical port p.el"),
    ("pump p at 1,1 foo=1", "no option foo"),
    ("blob b at 1,1", "unknown statement"),
    ("pump p at 1,1 rot=45", "rot must be"),
    ("sensor s at 1,1 side=x", "side=x"),
    ("valve3 v at 1,1 closed=c", "closed=c"),
    ("combi k at 4,8 h=6", "h too small"),
    ("pump p at 1,1 label=up", "label=up"),
    ("heatpump a at 1,1\nheatpump b at 9,1\nel a -> b", "between two outlines"),
])
def test_errors(body, msg):
    with pytest.raises(MgramError, match=msg):
        mgram.render("hydraulic\n" + body)


def test_allow_suppresses_one_check():
    assert messages("pump p at 2,2")
    assert messages("allow port : drawn for the catalog\npump p at 2,2") == []


def test_area_group_frame():
    d = mgram.render("hydraulic\narea hr : Boiler room {\n pump p at 2,2\n pump q at 6,2\n}\nvl p.out -> q.in\n"
                         "allow port : test")
    (fr,) = d.scene.frames
    assert fr.id == "hr" and fr.members == ["p", "q"]
    assert fr.box[0] < 40 - 12 and fr.box[2] > 120 + 12 and fr.box[1] < 40 - 12 - 15
    assert d.findings == []
