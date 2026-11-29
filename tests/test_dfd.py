# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import io
import re
from pathlib import Path

import pytest

import mgram
from mgram import scene as sc
from mgram.check import frames
from mgram.cli import main
from mgram.geometry import on_seg
from mgram.svg import render as svg_render
from mgram.theme import DEFAULT

EXAMPLES = Path(__file__).parent.parent / "examples" / "dfd"

SENSOR = """dfd
# a comment, kept by freeze
external phone : Phone app
boundary node : Sensor node {
  process fw : Firmware
}
boundary cloud : Cloud {
  process broker : Broker
  process api : API
  store db : Time series
}
flow phone -> fw : config
flow fw -> phone : readings
flow fw -> broker : telemetry
flow broker -> api : samples
flow api -> db : write
flow db -> api : history
"""


def render(text, **kw):
    return mgram.render(text, **kw)


def checks(body):
    return [f.check for f in render("dfd\n" + body).findings]


def test_placer_layers_left_to_right_and_keeps_groups_apart():
    d = render(SENSOR)
    x = {i: p.x for i, p in d.layout.elements.items()}
    assert x["phone"] < x["fw"] < x["broker"] < x["api"]
    assert d.layout.elements["fw"].y == d.layout.elements["phone"].y  # aligned: straight lines
    frames = {f.id: f.box for f in d.scene.frames}
    assert frames["node"][2] < frames["cloud"][0]
    assert d.findings == []


def test_placer_vertical_flag():
    d = render(SENSOR.replace("dfd\n", "dfd vertical\n", 1))
    y = {i: p.y for i, p in d.layout.elements.items()}
    assert y["phone"] < y["fw"] < y["broker"] < y["api"]
    assert {r.a.side for r in d.layout.connections[:3]} <= {"n", "s"}


def test_stores_sit_beside_their_only_process():
    p = render(SENSOR).layout.elements
    assert p["db"].x == p["api"].x and p["db"].y > p["api"].y


def test_placer_routes_long_lines_around_elements():
    d = render("dfd\nexternal a : A\nprocess b : B\nprocess c : C\nprocess s : S\nflow a -> b : x\n"
               "flow b -> c : y\nflow c -> s : z\nflow s -> a : w\n")
    assert [f.check for f in d.findings] == []


def test_placer_reverses_the_later_flow_of_a_cycle():
    d = render("dfd\nprocess a : A\nprocess b : B\nprocess c : C\nflow a -> b : x\nflow b -> c : y\nflow c -> a : z\n")
    x = {i: p.x for i, p in d.layout.elements.items()}
    assert x["a"] < x["b"] < x["c"]


def test_auto_ports_spread_opposite_flows():
    d = render(SENSOR.replace("dfd\n", "dfd separate\n", 1))
    there, back = d.layout.connections[:2]
    assert (there.a.side, there.b.side, back.a.side, back.b.side) == ("e", "w", "w", "e")
    assert len(there.pts) == len(back.pts) == 2  # straight
    assert abs(there.pts[0][1] - back.pts[0][1]) >= 20


def test_named_side_and_facing_side():
    d = render("dfd\nexternal a at 2,2 : A\nprocess b at 12,2 : B\nflow a.s -> b : x\nflow b -> a : y\n")
    first, second = d.layout.connections
    assert first.a.side == "s" and second.a.side == "w" and second.b.side == "e"
    assert first.pts[0][1] == 65


def test_round_outline_ports_lie_on_the_circle():
    d = render(SENSOR)
    fw = d.layout.elements["fw"]
    cx, cy, r = fw.x, fw.y, (fw.box[2] - fw.box[0]) / 2
    for c in d.layout.connections:
        for e, pt in ((c.a, c.pts[0]), (c.b, c.pts[-1])):
            if e.el is fw:
                assert abs((pt[0] - cx) ** 2 + (pt[1] - cy) ** 2 - r * r) < 1


def test_user_via_on_an_auto_route():
    d = render("dfd\nexternal a at 2,2 : A\nprocess b at 14,2 : B\nflow a -> b via 8,8 : x\nflow b -> a : y\n")
    pts = d.layout.connections[0].pts
    assert any(on_seg((160, 160), p, q) for p, q in zip(pts, pts[1:]))


def test_freeze_round_trip(tmp_path, capsys, monkeypatch):
    frozen = mgram.freeze(SENSOR)
    assert "# a comment, kept by freeze" in frozen and "process fw col=0 row=0 : Firmware" in frozen
    assert "boundary cloud col=2 row=" in frozen and " via " not in frozen
    assert re.sub(r" col=\d+ row=\d+", "", frozen) == SENSOR
    assert render(frozen).svg == render(SENSOR).svg
    assert mgram.freeze(frozen) == frozen
    src = tmp_path / "x.mgram"
    src.write_text(SENSOR)
    with pytest.raises(SystemExit) as e:
        main(["freeze", str(src)])
    assert e.value.code == 0 and src.read_text() == frozen and capsys.readouterr() == ("", "")
    monkeypatch.setattr("sys.stdin", io.StringIO(SENSOR))
    with pytest.raises(SystemExit):
        main(["freeze", "-"])
    assert capsys.readouterr().out == frozen


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.mgram")), ids=lambda p: p.stem)
def test_freeze_keeps_each_example(path):
    text = path.read_text()
    frozen = mgram.freeze(text)
    assert render(frozen, base=EXAMPLES).svg == render(text, base=EXAMPLES).svg


def test_frozen_file_with_one_changed_hint():
    frozen = mgram.freeze(SENSOR)
    d = render(re.sub(r"store db col=\d+ row=\d+", "store db col=1 row=-1", frozen))
    p = d.layout.elements
    assert p["db"].x == p["api"].x and p["db"].y < p["api"].y  # above the process now
    assert d.findings == []


def test_hints_replace_computed_values():
    p = render(SENSOR.replace("store db :", "store db col=2 :")).layout.elements
    assert p["db"].x > p["api"].x and p["db"].y == p["api"].y
    with pytest.raises(mgram.MgramError, match="placer hints"):
        render("dfd\nprocess a at 2,2 col=1 : A\n")
    with pytest.raises(mgram.MgramError, match="no option col"):
        render("hydraulic\npump p at 2,2 col=1\n")


def test_freeze_needs_a_placer():
    with pytest.raises(mgram.MgramError, match="no placer"):
        mgram.freeze("hydraulic\npump p\n")


@pytest.mark.parametrize("body, check", [
    ("external a : A\nprocess b : B\nflow a -> b\nflow b -> a : y", "flow-label"),
    ("external a : A\nstore s : S\nflow a -> s : x", "flow-process"),
    ("store s : S\nstore t : T\nflow s -> t : x", "flow-process"),
    ("external a : A\nprocess b : B\nflow a -> b : x", "flow-process"),
    ("external a : A\nprocess b : B\nflow a -> b : x\nflow b -> a : y\nstore s : S", "unconnected"),
    ("external a : A\nprocess b w=2 : A long label\nflow a -> b : x\nflow b -> a : y", "label-fit"),
])
def test_semantic_checks(body, check):
    assert check in checks(body)


def test_clean_diagram_has_no_findings():
    assert checks("external a : A\nprocess b : B\nflow a -> b : x\nflow b -> a : y") == []


def test_frame_checks():
    s = sc.Scene(elements=[sc.Shape("a", "box", (0, 0, 40, 40), 1), sc.Shape("b", "box", (60, 0, 100, 40), 2)],
                 frames=[sc.Frame("g", "zone", (-10, -10, 50, 50), 3, ["a"]),
                         sc.Frame("h", "zone", (40, 20, 120, 60), 4, ["b"])])
    assert [f.message for f in frames(s, DEFAULT)] == ["frames of zone g and zone h overlap"]
    s.frames[0].box = (-10, -10, 110, 50)
    s.frames.pop()
    (f,) = frames(s, DEFAULT)
    assert f.line == 2 and "box b lies inside the frame of zone g" in f.message


def test_border_checks():
    s = sc.Scene(frames=[sc.Frame("g", "zone", (0, 0, 200, 100), 3, [])],
                 lines=[sc.Wire("a -> b", "flow", [(-50, 104), (150, 104)], 5, ("a", "b"))],
                 labels=[sc.LabelBox((180, 40, 230, 55), ["data"], "c -> d (line 6)", 6)])
    found = [(f.check, f.line) for f in frames(s, DEFAULT)]
    assert found == [("border", 5), ("border", 6)]


def test_nested_frames_are_members():
    d = render("dfd\nboundary o : O {\n boundary i : I {\n  process p : P\n }\n external e : E\n}\n"
               "flow e -> p : x\nflow p -> e : y\n")
    assert d.findings == []


def test_frame_is_as_wide_as_its_label():
    d = render("dfd\nexternal e : E\nboundary b : A rather long boundary name {\n process p : P\n}\n"
               "flow e -> p : x\nflow p -> e : y\n")
    f = d.scene.frames[0].box
    lab = next(l.box for l in d.scene.labels if l.owner == "b")
    assert f[0] < lab[0] and lab[2] < f[2] and d.findings == []


def test_detail_marker_link_and_check(tmp_path):
    text = "dfd\nmultiprocess p detail=sub.mgram : P\nexternal e : E\nflow e -> p : x\nflow p -> e : y\n"
    d = render(text, base=tmp_path)
    (f,) = d.findings
    assert f.check == "detail" and f.line == 2 and "sub.mgram" in f.message
    assert next(s for s in d.scene.elements if s.id == "p").link == "sub.mgram"
    (tmp_path / "sub.mgram").write_text("dfd\n")
    assert render(text, base=tmp_path).findings == []


def test_help_explains_the_placer(capsys):
    with pytest.raises(SystemExit):
        main(["help", "dfd"])
    out = capsys.readouterr().out
    assert "Layout (placer)" not in out and "mgram help -v dfd" in out
    assert "--png scales by 1.5" in out
    with pytest.raises(SystemExit):
        main(["help", "-v", "dfd"])
    out = capsys.readouterr().out
    assert "Layout (placer)" in out and "col=N" in out and "Elements of kind store" in out
    assert "--png scales by 1.5" in out


def test_svg_draws_detail_links_from_a_mapping():
    d = mgram.render("dfd\nexternal a : A\nmultiprocess p detail=sub.mgram : P\nflow a -> p : data\n"
                         "flow p -> a : reply\n")
    out = svg_render(d.scene, d.theme, links={"sub.mgram": "sub.html#x"})
    assert '<a href="sub.html#x"><title>detail: sub.mgram</title><rect' in out and ".mg-link{" in out
    assert svg_render(d.scene, d.theme, links={}) == d.svg


PAIR = "external a : A\nprocess b : B\nexternal c : C\nflow b -> c : out\n"


def line_labels(d):
    return {l.owner: l.lines for l in d.scene.labels if not l.inside}


def test_opposite_flows_share_one_line_with_two_heads():
    d = render("dfd\n" + PAIR + "flow a -> b : x\nflow b -> a : y\n")
    (w,) = [w for w in d.scene.lines if "a" in w.ends]
    assert w.id == "flow a <-> b" and w.heads == (10, 10) and w.line == 6
    assert w.pts[0][0] < w.pts[-1][0] and len(w.pts) == 2
    assert line_labels(d)[w.name] == ["x →", "← y"] and d.findings == []
    assert sum(isinstance(p, sc.Polygon) and p.cls == "arrow-flow" for p in d.scene.items) == 3
    assert "← y" in d.svg


def test_flows_in_one_direction_share_one_line_with_one_head():
    d = render("dfd\n" + PAIR + "flow a -> b : x\nflow a -> b : y\n")
    (w,) = [w for w in d.scene.lines if "a" in w.ends]
    assert w.id == "flow a -> b" and w.heads == (0, 10)
    assert line_labels(d)[w.name] == ["x", "y"] and d.findings == []


def test_three_flows_and_the_first_sets_the_direction():
    d = render("dfd\n" + PAIR + "flow b -> a : x\nflow a -> b : y\nflow b -> a : z\n")
    (r,) = [r for r in d.layout.connections if r.a.el.id != "b" or r.b.el.id != "c"]
    assert (r.a.el.id, r.b.el.id, len(r.parts), r.heads) == ("b", "a", 3, (10, 10))
    assert r.pts[0][0] < r.pts[-1][0] and len(r.pts) == 2  # the placer puts b first
    assert line_labels(d)[r.name] == ["x →", "← y", "z →"]


def test_direction_marks_on_a_vertical_segment():
    d = render("dfd vertical\n" + PAIR + "flow a -> b : x\nflow b -> a : y\n")
    (r,) = [r for r in d.layout.connections if r.a.el.id == "a"]
    assert r.pts[0][0] == r.pts[-1][0] and r.pts[0][1] < r.pts[-1][1]
    assert line_labels(d)[r.name] == ["↓ x", "↑ y"]


def test_marks_follow_the_segment_that_carries_the_label():
    d = render("dfd\n" + PAIR + "flow a -> b : a long label\nflow b -> a : y\n")
    (r,) = [r for r in d.layout.connections if r.a.el.id == "a"]
    lab = next(l for l in d.layout.labels if l.owner == r.name)
    seg = next((p, q) for p, q in zip(r.pts, r.pts[1:])
               if min(p[0], q[0]) - 1 <= (lab.box[0] + lab.box[2]) / 2 <= max(p[0], q[0]) + 1
               and min(p[1], q[1]) - 1 <= (lab.box[1] + lab.box[3]) / 2 <= max(p[1], q[1]) + 1)
    assert lab.lines == r.text(seg)


def test_checks_report_each_statement_of_a_shared_line():
    found = render("dfd\nexternal a : A\nstore s : S\nflow a -> s : x\nflow s -> a\n").findings
    assert sorted((f.check, f.line) for f in found) == [("flow-label", 5), ("flow-process", 4),
                                                       ("flow-process", 5)]
    found = render("dfd\nexternal a : A\nprocess b : B\nflow a -> b : x\nflow a -> b : y\n").findings
    assert [(f.check, f.line) for f in found] == [("flow-process", 3)]


def test_flag_separate_draws_a_line_per_flow():
    text = "dfd separate\n" + PAIR + "flow a -> b : x\nflow b -> a : y\n"
    d = render(text)
    assert len(d.layout.connections) == 3 and all(w.heads == (0, 10) for w in d.scene.lines)
    assert sorted(map(tuple, line_labels(d).values())) == [("out",), ("x",), ("y",)]
    assert render(mgram.freeze(text)).svg == d.svg


def test_ports_and_via_keep_a_line_of_their_own():
    d = render("dfd\nexternal a at 2,2 : A\nprocess b at 14,2 : B\nflow a.s -> b : x\nflow b -> a : y\n"
               "flow b -> a.s : z\nflow a -> b via 8,8 : w\n")
    assert [[p.line for p in r.parts or [r]] for r in d.layout.connections] == [[4, 6], [5], [7]]


def test_freeze_keeps_a_shared_line():
    text = "dfd\n" + PAIR + "flow a -> b : x\nflow b -> a : y\n"
    assert render(mgram.freeze(text)).svg == render(text).svg
