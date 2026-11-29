# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""The UML types class, component and state, and the core features they brought: compartments, heads, end
labels, loops, reversed layering, the default direction, lines to frames and the size tall."""
from pathlib import Path

import pytest

import mgram
from mgram import MgramError, labels, parse, registry
from mgram.geometry import crossing, rect_ov, seg_hits, union
from mgram.check import size
from mgram import scene as sc
from mgram.theme import DEFAULT


EXAMPLES = Path(__file__).parent.parent / "examples"


def render(text):
    return mgram.render(text)


def checks(text):
    return [f.check for f in render(text).findings]


@pytest.mark.parametrize("name", ["class", "component", "state"])
def test_help_example_renders_clean(name):
    assert render(registry.get(name).example).findings == []


def test_continuation_lines_extend_the_label():
    m = parse("class\nclass a : A\n  | + x: int\n  # a comment\n  | + f(): void\nclass b\n")
    assert m.elements["a"].label == ["A", "+ x: int", "+ f(): void"] and m.elements["a"].line == 2
    with pytest.raises(MgramError, match="continues a label") as e:
        parse("class\nclass a\n | + x: int\n")
    assert e.value.line == 3


def test_size_tall():
    assert parse("state\nsize tall\nstate a\n").size == "tall"
    s = sc.Scene(size="large", elements=[sc.Shape("a", "k", (0, 0, 500, 900), 1)])
    assert "size tall" in size(s, DEFAULT)[0].fix


def test_box_grows_with_compartments():
    d = render("class\nclass a : Sampler | - period_s: uint16_t | + tick(): void\nclass b : B\n"
               "association a -> b\n")
    a, b = d.layout.elements["a"], d.layout.elements["b"]
    assert a.box[3] - a.box[1] > b.box[3] - b.box[1]
    texts = {tuple(l.lines): l for l in d.layout.labels if l.inside == "a"}
    assert texts[("Sampler",)].cls == "b" and texts[("+ tick(): void",)].anchor == "start"
    assert texts[("- period_s: uint16_t",)].box[3] <= texts[("+ tick(): void",)].box[1]
    assert sum(isinstance(p, sc.Polyline) for p in a.sym.prims) == 2  # two separators
    assert d.findings == []


def test_minimum_size_option():
    d = render("state\ninitial s\nstate a w=10 h=4 : A\ntransition s -> a\n")
    x0, y0, x1, y1 = d.layout.elements["a"].box
    assert (x1 - x0, y1 - y0) == (200, 80)


def test_hollow_head_shortens_the_line_and_parent_sits_above():
    d = render("class\nclass a : Base\nclass b : Child\ninherits b -> a\n")
    r = d.layout.connections[0]
    assert d.layout.elements["a"].y < d.layout.elements["b"].y  # reverse: the parent above
    line = next(p for p in d.scene.items if isinstance(p, sc.Polyline) and p.cls == "line-inherits")
    assert line.pts[-1] != r.pts[-1] and abs(line.pts[-1][1] - r.pts[-1][1]) == 14
    assert any(isinstance(p, sc.Polygon) and p.cls == "head-hollow" for p in d.scene.items)


def test_diamond_tail_and_end_labels():
    d = render("class\nclass a : A\nclass b : B\ncomposition a -> b from=1 to=0..*\n")
    assert any(isinstance(p, sc.Polygon) and p.cls == "head-filled" for p in d.scene.items)
    r, ends = d.layout.connections[0], [l for l in d.layout.labels if l.owner.startswith("composition")]
    assert [l.lines for l in ends] == [["1"], ["0..*"]]
    near = [min(abs(l.box[1] - p[1]), abs(l.box[3] - p[1])) for l, p in zip(ends, (r.pts[0], r.pts[-1]))]
    assert max(near) < 40 and d.findings == []


def test_unknown_head_is_rejected():
    with pytest.raises(ValueError, match="unknown head"):
        registry.ConnectionKind("x", "doc", head="star")


def test_self_transition_is_a_loop_beside_the_state():
    d = render("state\ninitial s\nstate a : A\ntransition s -> a\ntransition a -> a : tick\n")
    r, box = d.layout.connections[1], d.layout.elements["a"].box
    assert len(r.pts) == 4 and r.a.side == r.b.side == "e"
    assert all(x >= box[2] for x, _ in r.pts) and d.findings == []


def test_default_direction_and_flag_horizontal():
    src = "component\ncomponent a : A\ncomponent b : B\nuses a -> b\n"
    p = render(src).layout.elements
    assert p["a"].y < p["b"].y and p["a"].x == p["b"].x
    p = render(src.replace("component\n", "component horizontal\n", 1)).layout.elements
    assert p["a"].x < p["b"].x
    with pytest.raises(MgramError, match="no flag vertical"):
        render(src.replace("component\n", "component vertical\n", 1))


def test_transition_to_a_composite_ends_on_its_frame():
    d = render("state\ninitial s\nstate a : A\nstate c : C {\n initial c0\n state x : X\n transition c0 -> x\n}\n"
               "transition s -> a\ntransition a -> c : go\ntransition c -> a : stop\n")
    frame = next(f.box for f in d.scene.frames if f.id == "c")
    into, out = d.layout.connections[2:]
    assert into.pts[-1][1] == frame[1] and out.pts[0][1] == frame[1]
    assert d.findings == []
    with pytest.raises(MgramError, match="ends at an element"):
        render("class\npackage p {\n class a\n}\nclass b\nassociation b -> p\n")


def test_socket_and_lollipop():
    d = render("component\ncomponent a : A\ncomponent b : B\ninterface i : I\nprovides b -> i\nrequires a -> i\n")
    assert any(isinstance(p, sc.Path) and " A11,11 " in p.d for p in d.scene.items)
    p = d.layout.elements
    assert p["a"].y < p["i"].y < p["b"].y and d.findings == []


@pytest.mark.parametrize("body, check", [
    ("class a\nclass b\ninherits a -> b\ninherits b -> a\n", "inherit-cycle"),
    ("class a\nenum e : E | X\ninherits a -> e\n", "inherit-kind"),
    ("class a\nclass b\nrealizes a -> b\n", "inherit-kind"),
    ("class a\ninterface i\ninherits a -> i\n", "inherit-kind"),
    ("class a : A | - x: int | - x: long\n", "duplicate-member"),
    ("class a\nclass b\nattach a -> b\n", "attach"),
    ("class a\nnote n : why\nassociation n -> a\n", "attach"),
])
def test_class_checks(body, check):
    assert checks("class\n" + body) == [check]


def test_overloads_are_no_duplicates():
    assert checks("class\nclass a : A | + read(): int | + read(n: int): int\n") == []


def test_attribute_with_parentheses_stays_in_attributes_compartment():
    d = render("class\nclass ep : Endpoint\n  | endpoint: str (PK)\n  | registered: bool\n"
               "  | + sync(): void\n")
    assert d.findings == []
    a = d.layout.elements["ep"]
    texts = {tuple(l.lines): l for l in d.layout.labels if l.inside == "ep"}
    assert texts[("endpoint: str (PK)", "registered: bool")].anchor == "start"
    assert texts[("+ sync(): void",)].anchor == "start"
    assert texts[("endpoint: str (PK)", "registered: bool")].box[3] <= texts[("+ sync(): void",)].box[1]
    assert sum(isinstance(p, sc.Polyline) for p in a.sym.prims) == 2  # name | attrs | ops


def test_attribute_only_with_parentheses_has_two_compartments():
    d = render("class\nclass ep : Endpoint\n  | endpoint: str (PK)\n  | registered: bool\n")
    assert d.findings == []
    a = d.layout.elements["ep"]
    assert sum(isinstance(p, sc.Polyline) for p in a.sym.prims) == 1  # name | attrs (no empty ops box)


def test_bare_member_catches_unescaped_pipe():
    assert checks("class\nclass u : User\n  | role: ADMIN | USER\n") == ["bare-member"]
    assert checks("class\nclass u : User\n  | role: ADMIN \\| USER\n") == []
    assert checks("class\nclass u : User\n  | name\n  | email\n") == []
    assert checks("class\nenum r : Role | ADMIN | USER\n") == []
    assert checks("class\nallow bare-member : intentional\nclass u : User\n  | id: int\n  | raw\n") == []


def test_cross_axis_end_labels_get_enough_room():
    # Vertical flow (default): horizontal cross-axis edge between same-layer classes
    d = render("class\nclass top : Top\nclass ep : Endpoint\nclass site : Site\n"
               "directed top -> ep\ndirected top -> site\ndirected ep -> site to=0..1\n")
    assert d.findings == []
    # Horizontal flow: vertical cross-axis edge between same-layer classes
    dh = render("class horizontal\nclass top : Top\nclass er : EventResource\nclass res : Resource\n"
                "directed top -> er\ndirected top -> res\ndirected er -> res to=1\n")
    assert dh.findings == []
    # Both from= and to= on a cross-axis edge
    db = render("class\nclass top : Top\nclass a : Alpha\nclass b : Beta\n"
                "directed top -> a\ndirected top -> b\ncomposition a -> b from=1 to=0..*\n")
    assert db.findings == []


@pytest.mark.parametrize("body, check", [
    ("state a\nstate b\ntransition a -> b : go\n", "initial"),
    ("initial s\ninitial t\nstate a\ntransition s -> a\ntransition t -> a\n", "initial"),
    ("initial s\nstate a\ntransition s -> a : go\n", "initial"),
    ("initial s\nstate a\nstate b\ntransition s -> a\ntransition b -> a : x\n", "unreachable"),
    ("initial s\nstate a\nfinal f\nstate b\ntransition s -> a\ntransition a -> f : end\ntransition f -> b\n",
     "final"),
    ("initial s\nchoice c\nstate a\ntransition s -> c\ntransition c -> a : [x]\n", "choice"),
    ("initial s\nchoice c\nstate a\nstate b\ntransition s -> c\ntransition c -> a : go [x]\n"
     "transition c -> b : [else]\n", "choice"),
    ("initial s\nstate a\nstate b\nstate c\ntransition s -> a\ntransition a -> b : go\ntransition a -> c : go\n",
     "ambiguous"),
])
def test_state_checks(body, check):
    assert check in checks("state\n" + body)


def test_guards_tell_transitions_apart():
    assert checks("state\ninitial s\nstate a\nstate b\nstate c\ntransition s -> a\ntransition a -> b : go [x]\n"
                  "transition a -> c : go [else]\n") == []


def test_state_trigger_parsing_is_linear():
    from types import SimpleNamespace
    from mgram.types.state import trigger

    def parse_trigger(text):
        return trigger(SimpleNamespace(conn=SimpleNamespace(label=[text])))

    assert parse_trigger("go") == ("go", "")
    assert parse_trigger("go [x]") == ("go", "[x]")
    assert parse_trigger("[else]") == ("", "[else]")
    assert parse_trigger("go [x / y] / action") == ("go", "[x / y]")
    assert parse_trigger("go / action") == ("go", "")
    assert parse_trigger("/ action") == ("", "")
    assert parse_trigger("go [x] extra") == ("go [x] extra", "")
    unclosed = "a" + " " * 5000 + "["
    assert parse_trigger(unclosed) == (unclosed, "")


@pytest.mark.parametrize("body, check", [
    ("component a\ncomponent b\ncomponent c\nuses a -> b\n", "unconnected"),
    ("component a\ninterface i\nprovides i -> a\n", "interface-line"),
    ("component a\ninterface i\nuses a -> i\n", "interface-line"),
])
def test_component_checks(body, check):
    assert check in checks("component\n" + body)


def test_label_without_room_wraps_at_the_middle_space():
    assert labels.wrap(["backlog not empty"]) == ["backlog", "not empty"]
    assert labels.wrap(["tick"]) is None and labels.wrap(["a b", "c"]) is None


def test_frames_are_drawn_after_the_lines():
    svg = render("state\ninitial s\nstate a : A\nstate c : C {\n initial c0\n state x : X\n transition c0 -> x\n}\n"
                 "transition s -> a\ntransition a -> x : go\n").svg
    assert svg.rindex('class="gap"') < svg.index('class="composite"')


def test_ports_on_a_side_follow_the_direction_of_their_lines():
    d = render((EXAMPLES / "state" / "duty_cycle.mgram").read_text())
    segs = [(w, s) for w in d.scene.lines for s in w.segments()]
    assert not [1 for i, (w, (a, b)) in enumerate(segs) for v, (c, e) in segs[i + 1:]
                if v is not w and crossing(a, b, c, e)]


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*/*.mgram")), ids=lambda p: p.stem)
def test_frame_label_sits_left_unless_a_line_enters_there(path):
    d = mgram.render(path.read_text())
    if not d.layout or not hasattr(d.layout, "frames"):
        return
    for box, g, lab in d.layout.frames:
        if not lab:
            continue
        segs = [s for w in d.scene.lines for s in w.segments()]
        assert not any(seg_hits(a, b, lab.box) for a, b in segs), g.id
        if lab.box[0] > box[0] + 6:  # the leftmost place is taken by a line from above or a line label
            left = (box[0], lab.box[1], box[0] + 18 + lab.box[2] - lab.box[0], lab.box[3])
            enters = [a[0] for a, b in segs if a[0] == b[0] and min(a[1], b[1]) < box[1] + 1 < max(a[1], b[1]) + 2]
            assert any(left[0] < x < left[2] for x in enters) or any(
                l.ends and rect_ov(l.box, left, 0) for l in d.layout.labels), g.id


def test_lines_keep_out_of_a_loop_and_its_label():
    d = render("state\ninitial s\nstate a : A\nstate b : B\nstate c : C\ntransition s -> a\n"
               "transition a -> a : a long tick label\ntransition a -> b\ntransition b -> c\ntransition c -> a\n")
    loop = next(r for r in d.layout.connections if r.a.el is r.b.el)
    lab = next(l for l in d.layout.labels if l.owner == loop.name)
    keep = union([lab.box, (min(x for x, _ in loop.pts), min(y for _, y in loop.pts),
                            max(x for x, _ in loop.pts), max(y for _, y in loop.pts))])
    others = [s for r in d.layout.connections if r is not loop for s in zip(r.pts, r.pts[1:])]
    assert not any(seg_hits(a, b, keep) for a, b in others) and d.findings == []


def test_lines_from_a_parent_to_two_children_run_straight():
    d = render("class\ninterface p : Sensor\n  | + init(): int\n  | + read(m: Measurement*): int\n"
               "class a : Sht40\n  | - addr: uint8_t\nclass b : Bme280\n  | - calib: Bme280Calib\n"
               "class bus : I2cBus\n  | + transfer(addr, tx, rx): int\n"
               "realizes a -> p\nrealizes b -> p\ndirected a -> bus\ndirected b -> bus\n")
    assert [len(r.pts) for r in d.layout.connections] == [2, 2, 2, 2] and d.findings == []
