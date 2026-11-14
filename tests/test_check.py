from multigram import scene as sc
from multigram.check import geometric
from multigram.theme import DEFAULT


def found(scene, name=None):
    return [f for f in geometric(scene, DEFAULT) if name is None or f.check == name]


def shape(i, box, line=1):
    return sc.Shape(i, "box", box, line)


def wire(i, pts, line=1):
    return sc.Wire(i, "l", pts, line)


def test_clean_scene():
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40)), shape("b", (100, 0, 140, 40))],
                 lines=[wire("a->b", [(40, 20), (100, 20)])])
    assert found(s) == []


def test_overlap_proposes_a_move():
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40), 1), shape("b", (30, 0, 70, 40), 2)])
    (f,) = found(s, "overlap")
    assert f.line == 2 and "box b" in f.message and "box a" in f.message
    assert f.fix == "move b 1 units right"


def test_point_elements_are_ignored():
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40)), shape("j", (20, 20, 20, 20))])
    assert found(s) == []


def test_spacing_between_elements():
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40)), shape("b", (44, 0, 80, 40), 2)])
    (f,) = found(s, "spacing")
    assert "4 px" in f.message and f.fix.startswith("move b")


def test_touching_elements_are_attached():
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40)), shape("b", (40, 10, 60, 30))])
    assert found(s) == []


def test_line_through_element():
    s = sc.Scene(elements=[shape("a", (40, 0, 80, 40))], lines=[wire("x", [(0, 20), (120, 20)], 3)])
    (f,) = found(s, "through")
    assert f.line == 3 and "runs through box a near 0,1 -> 6,1" in f.message


def test_lines_on_top_and_too_close():
    s = sc.Scene(lines=[wire("x", [(0, 0), (100, 0)]), wire("y", [(50, 0), (150, 0)], 2)])
    assert len(found(s, "on-top")) == 1
    s = sc.Scene(lines=[wire("x", [(0, 0), (100, 0)]), wire("y", [(50, 4), (150, 4)], 2)])
    assert len(found(s, "spacing")) == 1


def test_crossings_above_limit():
    lines = [wire(f"h{i}", [(0, 10 * i + 5), (300, 10 * i + 5)]) for i in range(5)]
    lines += [wire(f"v{i}", [(10 * i + 5, 0), (10 * i + 5, 300)]) for i in range(4)]
    assert found(sc.Scene(lines=lines), "crossings") == []
    lines.append(wire("v9", [(200, 0), (200, 300)], 9))
    (f,) = found(sc.Scene(lines=lines), "crossings")
    assert "25 line crossings" in f.message


def test_label_overlaps():
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40))], lines=[wire("x", [(60, 0), (60, 100)])],
                 labels=[sc.LabelBox((30, 10, 70, 25), ["A"], "a", 1), sc.LabelBox((65, 20, 90, 30), ["B"], "x", 2)])
    msgs = [f.message for f in found(s, "label-overlap")]
    assert "label 'A' overlaps a" in msgs
    assert "label 'A' is crossed by x (line 1)" in msgs
    assert "label 'A' overlaps label 'B'" in msgs


def test_label_fit():
    inside = sc.LabelBox((5, 10, 35, 25), ["A"], "a", 1, inside="a")
    s = sc.Scene(elements=[shape("a", (0, 0, 40, 40))], labels=[inside])
    assert found(s) == []
    inside.box = (-10, 10, 50, 25)
    assert [f.check for f in found(s)] == ["label-fit"]


def test_size_proposes_next_setting():
    s = sc.Scene(size="small", size_line=4, elements=[shape("a", (0, 0, 500, 100))])
    (f,) = found(s, "size")
    assert f.line == 4 and "528 x 128" in f.message and "size medium" in f.fix
    s.size = "large"
    s.elements = [shape("a", (0, 0, 2000, 100))]
    assert "split" in found(s, "size")[0].fix
