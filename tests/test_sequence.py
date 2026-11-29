# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram import MgramError, parse
from mgram.cli import main

BASE = """sequence
participant a : A
participant b : Service B
participant c : C
"""


def render(body, head=BASE):
    return mgram.render(head + body)


def checks(body):
    return [f.check for f in render(body).findings]


def wire(d, line):
    return next(w for w in d.scene.lines if w.line == line)


def test_parser_units_without_id_and_message_groups():
    m = parse("sequence\nparticipant a\nalt : ok {\n  call a -> a : x\nelse : no\n  note over=a : n\n}\n")
    g = m.groups["@3"]
    assert (g.kind, g.label, g.members) == ("alt", ["ok"], ["@5", "@6"])
    assert m.connections[0].group == "@3"
    assert m.elements["@5"].kind == "else" and m.elements["@6"].opts == {"over": "a"}


def test_grid_types_still_need_ids():
    with pytest.raises(MgramError, match="expected 'process <id>"):
        mgram.render("dfd\nprocess : P\n")
    with pytest.raises(MgramError, match="expected 'boundary <id>"):
        mgram.render("dfd\nboundary : B {\nprocess p : P\n}\n")


def test_columns_follow_declaration_and_labels():
    d = render("call a -> b : x\nreply b -> a\ncall b -> c : x\nreply c -> b\n")
    xs = [l.x for l in d.layout.lanes]
    assert xs[0] < xs[1] < xs[2] and d.findings == []
    long = render("call a -> b : a much longer label than the others\nreply b -> a\ncall b -> c : x\nreply c -> b\n")
    ys = [l.x for l in long.layout.lanes]
    assert ys[1] - ys[0] > xs[1] - xs[0]
    (lab,) = [l for l in long.scene.labels if l.lines[0].startswith("a much")]
    assert ys[0] < lab.box[0] and lab.box[2] < ys[1]  # between the lifelines


def test_rows_in_source_order():
    d = render("call a -> b : one\nreply b -> a : two | lines\nsend c -> a : three\n")
    ys = [r.y for r in d.layout.rows]
    assert ys == sorted(ys) and ys[1] - ys[0] > ys[2] - ys[1]  # two label lines need more room
    pts = wire(d, 7).pts
    assert pts[0][0] > pts[1][0] and pts[0][1] == pts[1][1]  # right to left, horizontal


def test_activation_from_call_to_reply_and_nesting():
    d = render("call a -> b : x\ncall b -> c : y\nreply c -> b\nreply b -> a\n")
    bars = {(b.lane, b.level): b for b in d.layout.bars}
    rows = d.layout.rows
    assert (bars[1, 0].y0, bars[1, 0].y1) == (rows[0].y, rows[3].y)
    assert (bars[2, 0].y0, bars[2, 0].y1) == (rows[1].y, rows[2].y)
    assert wire(d, 5).pts[0][0] == d.layout.lanes[0].x
    assert wire(d, 5).pts[-1][0] == d.layout.lanes[1].x - 5  # ends at the bar
    assert d.findings == []


def test_self_call_nests_a_short_bar():
    d = render("call a -> b : x\ncall b -> b : work\nreply b -> a\nsend b -> c : y\n")
    stub = next(b for b in d.layout.bars if b.level == 1)
    assert stub.lane == 1 and stub.y1 - stub.y0 < 30
    pts = wire(d, 6).pts
    assert len(pts) == 4 and pts[-1][0] == d.layout.lanes[1].x + 10
    assert d.findings == []


def test_self_call_on_an_idle_lifeline_starts_and_ends_on_one_bar():
    d = render("send a -> b : x\ncall b -> b : work\nsend b -> c : y\n")
    bar = d.layout.bars[0]
    pts = wire(d, 6).pts
    assert bar.level == 0 and bar.y0 < pts[0][1] and bar.y1 > pts[-1][1]
    assert pts[0][0] == pts[-1][0] == d.layout.lanes[1].x + 5
    assert d.findings == []


def label_of(d, text):
    return next(l for l in d.scene.labels if l.lines == [text])


def test_label_of_a_long_message_sits_at_the_middle_of_its_arrow():
    d = render("send a -> c : across\nsend b -> a : x\n")
    box, xs = label_of(d, "across").box, [l.x for l in d.layout.lanes]
    assert abs((box[0] + box[2]) / 2 - (xs[0] + xs[2]) / 2) < 3
    assert d.findings == []


def test_label_of_a_long_message_keeps_clear_of_a_bar():
    d = render("call a -> b : x\nsend a -> c : a long label over b\nreply b -> a\n")
    assert d.layout.bars
    box = label_of(d, "a long label over b").box
    x = d.layout.lanes[1].x
    assert box[2] < x - 5 or box[0] > x + 5
    assert d.findings == []


def test_alt_branches_reply_to_the_same_call():
    d = render("call a -> b : x\nalt : ok {\n  reply b -> a : yes\nelse\n  reply b -> a : no\n}\n"
               "send b -> c : y\n")
    (bar,) = d.layout.bars
    assert bar.y1 == d.layout.rows[-2].y and d.findings == []
    assert "[else]" in d.svg


def test_fragment_frames_enclose_their_content():
    d = render("loop : 3 times {\n  opt : ready {\n    send a -> b : x\n  }\n}\nsend b -> c : y\n")
    frames = {f.kind: f.box for f in d.scene.frames}
    inner, outer = frames["opt"], frames["loop"]
    assert outer[0] < inner[0] and outer[1] < inner[1] and inner[2] < outer[2] and inner[3] < outer[3]
    pts = wire(d, 7).pts
    assert inner[0] < pts[0][0] < pts[1][0] < inner[2] and inner[1] < pts[0][1] < inner[3]
    assert wire(d, 10).pts[0][1] > outer[3]
    assert d.findings == []


def test_guards_stay_between_lifelines():
    d = render("alt : a rather long guard text {\n  send a -> c : x\nelse : another long guard\n"
               "  send c -> a : y\n}\nsend a -> b : z\n")
    xs = [l.x for l in d.layout.lanes]
    for l in d.scene.labels:
        if l.lines[0].startswith("["):
            assert xs[0] < l.box[0] and l.box[2] < xs[1]
    assert d.findings == []


def test_notes_and_ref():
    d = render("note right=a : beside a\nnote over=b,c : across\nref over=a,b detail=x.mgram : sub\n"
               "send a -> c : x\nsend c -> b : y\n")
    notes = [s for s in d.scene.elements if s.kind in ("note", "ref")]
    xs = [l.x for l in d.layout.lanes]
    assert notes[0].box[0] > xs[0] and notes[0].box[2] < xs[1]
    assert notes[1].box[0] < xs[1] and notes[1].box[2] > xs[2]
    assert notes[2].link == "x.mgram"
    assert [f.check for f in d.findings] == ["detail"]


def test_numbered_counts_labelled_messages():
    d = mgram.render("sequence numbered\nparticipant a\nparticipant b\ncall a -> b : x\nreply b -> a\n"
                         "send a -> b : y\n")
    assert [r.label for r in d.layout.rows] == [["1. x"], [], ["2. y"]]


def test_divider_and_delay():
    d = render("send a -> b : x\ndivider : reset\ndelay : 10 min\nsend b -> c : y\n")
    assert 'class="divider"' in d.svg and 'class="delay"' in d.svg and d.findings == []


@pytest.mark.parametrize("body, check", [
    ("reply b -> a : x\nsend a -> b : y\nsend b -> c : z", "reply"),
    ("call a -> b : x\ncall b -> c : y\nreply c -> b\nreply c -> a", "reply"),
    ("call a -> b : x\nsend b -> c : y", "no-reply"),
    ("alt : x {\n  call a -> b : x\nelse\n  send a -> c : y\n}\nreply b -> a", "no-reply"),
    ("send a -> b : x\nsend b -> c : y\nopt : z {\n}", "empty"),
    ("alt : z {\n  send a -> b : x\nelse\n}\nsend b -> c : y", "empty"),
    ("send a -> b : x", "unused"),
    ("send a -> b\nsend b -> c : y", "message-label"),
])
def test_semantic_checks(body, check):
    assert check in checks(body)


def test_no_reply_in_a_branch_says_where_the_reply_goes():
    f = render("alt : x {\n  call a -> b : x\nelse\n  send a -> c : y\n}\nreply b -> a").findings
    msg = next(f for f in f if f.check == "no-reply")
    assert "no reply in its alt branch" in msg.message and "answers no call" in msg.fix


@pytest.mark.parametrize("body, msg", [
    ("send a -> d : x", "unknown element 'd'"),
    ("else : x", "directly inside alt"),
    ("opt {\n  and\n}", "directly inside par"),
    ("note a : x", "already used in line 2; note takes no id: write 'note over=a : x' or 'note left=a : x'"),
    ("note over=a", "needs a label"),
    ("note left=a,b : x", "takes one participant"),
    ("note over=d : x", "'d' is not a participant"),
    ("ref right=a : x", "no option right"),
    ("ref : x", "expected 'ref over="),
    ("send a.p -> b : x", "two participants"),
    ("participant d at 1,1", "no 'at'"),
    ("text at 1,1 : x", "no 'text at'"),
    ("divider detail=x.mgram", "no detail"),
    ("loop {\n  participant d\n}", "outside fragments"),
])
def test_syntax_errors(body, msg):
    with pytest.raises(MgramError, match=msg):
        render(body)


def test_freeze_and_catalog():
    with pytest.raises(MgramError, match="no placer"):
        mgram.freeze(BASE + "send a -> b : x\n")
    assert mgram.catalog("sequence").findings == []


def test_help(capsys):
    with pytest.raises(SystemExit):
        main(["help", "sequence"])
    out = capsys.readouterr().out
    assert "note over=<id>" in out and "else [: guard]" in out and "ports:" not in out and "Grid units" not in out
    assert "no-reply" in out and "size large" in out
