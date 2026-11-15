import pytest

import multigram
from multigram import MultigramError, registry, route
from multigram.place import Placement
from multigram.registry import E, W, ConnectionKind, DiagramType, ElementKind, GroupKind, Port, Symbol
from multigram.scene import Rect


def box(o, g):
    w = float(o.get("w", 4)) * 10
    return Symbol([Rect(-w, -20, w, 20)], {"in": Port(-w, 0, *W), "out": Port(w, 0, *E)}, (-w, -20, w, 20))


def placer(model, dtype, boxes, theme):
    return Placement({i: (n * 8, 2) for n, i in enumerate(model.elements)})


DEMO = DiagramType("demo", "test type", [ElementKind("box", box, "a box", options={"w": "width"},
                                                     label_inside=True)],
                   [ConnectionKind("flow", "data flow", "Flow", head="arrow")],
                   groups=[GroupKind("zone", "trust boundary")], placer=placer)
NOPLACER = DiagramType("demo2", "no placer", DEMO.elements, DEMO.connections)


@pytest.fixture(autouse=True)
def demo_types():
    registry.register(DEMO)
    registry.register(NOPLACER)
    yield
    registry._types.pop("demo"), registry._types.pop("demo2")


def test_builtin_types():
    assert "hydraulic" in multigram.diagram_types()


def test_placer_supplies_positions():
    d = multigram.render("demo legend\nbox a : A\nbox b : B\nflow a.out -> b.in")
    assert [(p.x, p.y) for p in d.layout.elements.values()] == [(0, 40), (160, 40)]
    assert d.layout.connections[0].pts == [(40, 40), (120, 40)]
    assert d.findings == []
    assert 'class="arrow-flow"' in d.svg and ">Flow<" in d.svg


def test_mixed_positions_are_an_error():
    with pytest.raises(MultigramError, match="no 'at X,Y'") as e:
        multigram.render("demo\nbox a at 1,1\nbox b")
    assert e.value.line == 3


def test_missing_position_without_placer():
    with pytest.raises(MultigramError, match="has no placer"):
        multigram.render("demo2\nbox a")


def test_label_inside_and_fit():
    d = multigram.render("demo\nbox a at 2,2 : A")
    assert d.scene.labels[0].inside == "a" and d.findings == []
    d = multigram.render("demo\nbox a at 2,2 w=1 : A very long label")
    assert [f.check for f in d.findings] == ["label-fit"]


def test_nested_group_frames():
    d = multigram.render("demo\nzone outer : Outer {\n zone inner : Inner {\n  box a at 2,2\n }\n box b at 10,2\n}")
    frames = {f.id: f.box for f in d.scene.frames}
    o, i = frames["outer"], frames["inner"]
    assert o[0] < i[0] and o[1] < i[1] and o[2] > i[2] and o[3] > i[3]


def test_empty_group_is_an_error():
    with pytest.raises(MultigramError, match="no members"):
        multigram.render("demo\nbox a at 1,1\nzone z {\n}")


def test_routing_legs():
    g = 20
    assert route.leg((0, 0), (100, 0), "h", "h", g) == [(100, 0)]
    assert route.leg((0, 0), (100, 60), "h", "v", g) == [(100, 0), (100, 60)]
    assert route.leg((0, 0), (100, 60), "h", "h", g) == [(50, 0), (50, 60), (100, 60)]
    assert route.leg((0, 0), (100, 60), "v", None, g) == [(0, 60), (100, 60)]
    assert route.to_box((0, 0), (40, -20, 80, 20), "h") == [(40, 0)]


def test_via_points_and_simplification():
    d = multigram.render("demo\nbox a at 2,2\nbox b at 12,6\nflow a.out -> b.in via 8,2 8,6")
    assert d.layout.connections[0].pts == [(80, 40), (160, 40), (160, 120), (200, 120)]


def test_custom_theme():
    theme = multigram.Theme(palette={**multigram.theme.PALETTE, "fg": "#000001"})
    assert "#000001" in multigram.render("demo\nbox a at 2,2", theme=theme).svg
