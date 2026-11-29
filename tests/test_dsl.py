# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

from mgram import MgramError, parse, render
from mgram.dsl import Ref


def test_statements():
    m = parse("""demo legend
# comment
size large
allow crossings : bus topology
box a at 1,2.5 w=3 big : A | first
box b at 4 , 5
line a.out -> b via 2,3 4,4 dashed : x | y
grp g : Group {
  box c at 6,6
  grp h {
    box d at 7,7
  }
}
text at 1,1 : note
""")
    assert m.type == "demo" and m.flags == {"legend"}
    assert m.size == "large" and m.size_line == 3
    assert m.allows == {"crossings": ("bus topology", 4)}
    a = m.elements["a"]
    assert (a.kind, a.at, a.opts, a.label, a.line) == ("box", (1, 2.5), {"w": "3", "big": True}, ["A", "first"], 5)
    assert m.elements["b"].at == (4, 5)
    c = m.connections[0]
    assert (c.kind, c.a, c.b, c.vias, c.opts, c.label) == (
        "line", Ref("a", "out"), Ref("b", None), [(2, 3), (4, 4)], {"dashed": True}, ["x", "y"])
    assert m.groups["g"].members == ["c", "h"] and m.groups["g"].label == ["Group"]
    assert m.groups["h"].parent == "g" and m.groups["h"].members == ["d"]
    assert m.elements["d"].group == "h"
    assert m.texts[0].at == (1, 1) and m.texts[0].label == ["note"]


def test_label_with_colons_and_arrow_without_spaces():
    m = parse("demo\nbox a at 1,1 : A: x, B: y\nline a.p->a.q")
    assert m.elements["a"].label == ["A: x, B: y"]
    assert m.connections[0].b == Ref("a", "q")


def test_escaped_pipe_in_label():
    m = parse("demo\nbox a at 1,1 : O_RDONLY \\| O_CREAT | \\|x\\|\n  | a \\| b\n")
    assert m.elements["a"].label == ["O_RDONLY | O_CREAT", "|x|", "a | b"]


@pytest.mark.parametrize("src, msg, line", [
    ("demo\n}", "without an open group", 2),
    ("demo\ng x {\nbox a at 1,1", "not closed", 2),
    ("demo\nsize huge", "size small", 2),
    ("demo\nallow crossings", "allow <check> : reason", 2),
    ("demo\ntext at 1,1", "text at X,Y : label", 2),
    ("demo\nline a -> b via", "via", 2),
    ("demo\nbox a at 1;2", "point", 2),
    ("demo\nbox a =x", "unexpected", 2),
    ("", "empty", 1),
])
def test_syntax_errors(src, msg, line):
    with pytest.raises(MgramError, match=msg) as e:
        parse(src)
    assert e.value.line == line


@pytest.mark.parametrize("body, msg", [
    ("blob b at 1,1", "unknown statement 'blob'"),
    ("pump p at 1,1 foo=1", "no option foo"),
    ("pump p at 1,1\nwater p.in -> p.out", "unknown connection kind 'water'"),
    ("pump p at 1,1\nvl p.out -> q.in", "unknown element 'q'"),
    ("pump p at 1,1\nvl p.out -> p.in shiny", "no option shiny"),
    ("room r {\npump p at 1,1\n}", "unknown group kind 'room'"),
    ("allow nothing : x", "unknown check 'nothing'"),
    ("pump p at 1,1\npump p at 2,2", "id 'p' already used in line 2$"),
])
def test_validation_against_type(body, msg):
    with pytest.raises(MgramError, match=msg):
        render("hydraulic\n" + body)


def test_unknown_type_and_flag():
    with pytest.raises(MgramError, match="unknown diagram type"):
        render("nosuchtype\n")
    with pytest.raises(MgramError, match="no flag"):
        render("hydraulic shiny\npump p at 1,1")


def test_size_argument_replaces_the_size_of_the_source():
    text = "hydraulic\nsize small\npump p at 1,1\n"
    assert render(text, size="large").scene.size == "large"
    assert render(text).scene.size == "small"
    with pytest.raises(MgramError, match="unknown size 'huge'"):
        render(text, size="huge")


def test_highlight_is_a_flag_not_an_id():
    m = parse("packet\nfield highlight bits=8 : Flags\n")
    (e,) = m.elements.values()
    assert e.opts.get("highlight") is True and e.id.startswith("@")


def test_per_kind_flags_do_not_block_ids_elsewhere():
    m = parse("block\nblock pipe : Pipe\nblock var : Var\nblock shade : Shade\n")
    assert list(m.elements) == ["pipe", "var", "shade"]
