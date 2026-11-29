# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram import MgramError


def render(body, head="packet\n", **kw):
    return mgram.render(head + body, **kw)


def checks(body, head="packet\n"):
    return [f.check for f in render(body, head).findings]


def segs(d, i):
    f = next(f for f in d.layout.fields if f.el.id == i)
    return [(s.row, s.b0, s.b1, s.open0, s.open1) for s in f.segs]


def ruler(d):
    return [l.lines[0] for l in d.scene.labels if l.owner == "ruler"]


def test_fields_wrap_into_rows_of_32_bits():
    d = render("field a bits=16 : A\nfield b bytes=2 : B\nfield c bits=32 : C\n")
    assert segs(d, "a") == [(0, 0, 16, False, False)] and segs(d, "b") == [(0, 16, 32, False, False)]
    assert segs(d, "c") == [(1, 0, 32, False, False)] and d.layout.rows == [0, 32] and d.findings == []
    assert d.layout.cell == 20


def test_a_field_across_the_row_end_continues_with_open_sides():
    d = render("field a bits=24 : A\nfield b bits=48 : Address\nfield c bits=24 : C\n")
    assert segs(d, "b") == [(0, 24, 32, False, True), (1, 0, 32, True, True), (2, 0, 8, True, False)]
    assert d.svg.count('class="cut"') == 6 and d.findings == []
    texts = [l for l in d.scene.labels if l.lines == ["Address"]]
    assert len(texts) == 1 and texts[0].inside == "b #2"


def test_ruler_width_and_byte_offsets():
    d = render("ruler width=16\nfield a bytes=6 : A\n")
    assert len(d.layout.rows) == 3 and [l.lines[0] for l in d.scene.labels if l.owner == "offset"] == ["0", "2", "4"]
    assert ruler(d) == [str(n) for n in range(16)]


def test_ruler_numbers_lsb_and_msb_first():
    assert ruler(render("field a bits=32 : A\n")) == [str(n) for n in range(32)]
    d = render("ruler offsets=none\nfield a bits=32 : A\n", "packet msb\n")
    assert ruler(d) == [str(n) for n in range(31, -1, -1)]
    assert not [l for l in d.scene.labels if l.owner == "offset"]
    assert ruler(render("ruler step=8\nfield a bits=32 : A\n", "packet msb\n")) == ["24", "16", "8", "0"]


def test_ruler_step_follows_the_cell_width():
    d = render("size small\nfield a bits=32 : A\n")
    assert d.layout.cell < 13 and ruler(d)[:3] == ["0", "2", "4"]


def test_variable_field_takes_its_row_and_hides_the_offsets_after_it():
    d = render("field a bits=16 : A\nfield o var : Options\nfield c bits=32 : CRC\n")
    assert segs(d, "o") == [(0, 16, 32, False, False)] and segs(d, "c") == [(1, 0, 32, False, False)]
    assert d.layout.rows == [0, None] and d.findings == []
    assert len([p for p in d.scene.items if getattr(p, "cls", "") == "edge" and len(p.pts) > 2]) == 1


def test_anonymous_var_fields():
    d = render("field var : Options\nreserved var : Pad\n")
    assert d.findings == [] and [f.el.id for f in d.layout.fields] == ["@2", "@3"]


def test_narrow_fields_turn_their_text_and_grow_the_row():
    d = render("field a bits=1 : ACK\nfield b bits=1 : RxAdd\nfield c bits=30 : C\n")
    a = next(l for l in d.scene.labels if l.lines == ["ACK"])
    assert a.box[2] - a.box[0] < a.box[3] - a.box[1] and d.svg.count("rotate(270)") == 2
    assert d.layout.row_h > 36 and d.findings == []


def test_reserved_is_hatched_and_needs_no_label():
    d = render("reserved bits=8\nfield a bits=24 : A\n")
    assert 'class="hatch"' in d.svg and [l.lines for l in d.scene.labels if l.inside] == [["A"]]


def test_sections_get_a_bracket_and_a_title():
    d = render("section : Header {\n  field a bits=16 : A\n}\nsection : Payload {\n  field p var : P\n}\n")
    assert d.svg.count('class="bracket"') == 2 and {"Header", "Payload"} <= {l.lines[0] for l in d.scene.labels}
    assert d.findings == []


@pytest.mark.parametrize("body, head, check", [
    ("field a bits=1 : A long name\nfield b bits=31 : B", "packet\n", "field-text"),
    ("field a bits=12 : A", "packet\n", "length"),
    ("field a bits=12 : A\nfield p var : P", "packet\n", "length"),
    ("field a bits=24 : A", "packet msb\n", "length"),
    ("".join(f"field f{i} bits=32 : F\n" for i in range(16)), "packet\n", "size"),
])
def test_checks(body, head, check):
    d = render(body, head)
    assert check in [f.check for f in d.findings] and all(f.fix for f in d.findings)


def test_length_fix_names_the_padding():
    f = render("field a bits=12 : A\n").findings[0]
    assert "reserved bits=4" in f.fix


@pytest.mark.parametrize("body, msg", [
    ("field a bits=0", "must be positive"),
    ("field a bits=-4", "must be positive"),
    ("field a bits=1.5", "whole number"),
    ("field a bits=8 bytes=1", "one of bits="),
    ("field a", "one of bits="),
    ("field a var bits=8", "one of bits="),
    ("ruler width=0\nfield a bits=8", "must be positive"),
    ("ruler width=12 offsets=bytes\nfield a bits=8", "multiple of 8"),
    ("ruler\nruler\nfield a bits=8", "one ruler"),
    ("section : S {\n  section : T {\n    field a bits=8\n  }\n}", "another section"),
    ("section : S {\n}\nfield a bits=8", "needs a field"),
    ("ruler", "needs a field"),
    ("field a bits=8\ntext at 1,1 : x", "no 'text at'"),
])
def test_errors(body, msg):
    with pytest.raises(MgramError, match=msg):
        render(body + "\n")


def test_size_sets_the_cell_width():
    cells = [render(f"size {s}\nfield a bits=32 : A\n").layout.cell for s in ("small", "medium", "large")]
    assert cells[0] < cells[1] < cells[2] <= 48
    for s, w in (("small", 360), ("medium", 720)):
        x0, _, x1, _ = render(f"size {s}\nfield a bits=32 : A\n").scene.bounds()
        assert x1 - x0 + 28 <= w
