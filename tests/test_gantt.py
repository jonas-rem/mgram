# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import datetime as dt

import pytest

import mgram
from mgram import MgramError
from mgram.cli import main
from mgram.text import width

MS = "gantt\naxis unit=ms\n"


def render(body, head=MS):
    return mgram.render(head + body)


def checks(body, head=MS):
    return [f.check for f in render(body, head).findings]


def item(d, i):
    return d.layout.items[i]


def test_rows_follow_the_source_with_sections_and_lanes():
    d = render("task a dur=10 : A\nsection : S {\n  lane l : L {\n    bar b dur=5 : x\n    milestone m\n  }\n"
               "  task c dur=10 : C\n}\nmilestone done : Done\n")
    rows = d.layout.rows
    assert [(r.kind, r.label, r.indent) for r in rows] == [
        ("task", ["A"], 0), ("section", ["S"], 0), ("lane", ["L"], 12), ("task", ["C"], 12),
        ("milestone", ["Done"], 0)]
    assert [it.el.id for it in rows[2].items] == ["b", "m"]
    ys = [r.y for r in rows]
    assert ys == sorted(ys) and d.findings == []


def test_default_start_follows_the_bar_or_task_before():
    d = render("lane l : L {\n  bar a dur=10 : a\n  bar b dur=20 : b\n  milestone m\n}\ntask t dur=5 : T\n"
               "task u dur=5 : U\n")
    assert [(item(d, i).t0, item(d, i).t1) for i in "abmtu"] == [(0, 10), (10, 30), (30, 30), (0, 5), (5, 10)]


def test_after_with_offset_several_ids_and_forward_references():
    d = render("task a after=b+5 dur=10 : A\ntask b start=20 dur=30 : B\ntask c after=a,b-10 dur=1 : C\n")
    assert (item(d, "a").t0, item(d, "c").t0) == (55, 55)


def test_dep_sets_the_start_of_its_target():
    d = render("task a dur=10 : A\ntask b start=30 dur=5 : B\ntask c dur=5 : C\ndep a -> c\ndep b -> c\n")
    assert item(d, "c").t0 == 35 and d.findings == []


def test_units_convert_to_the_axis_unit_and_default_to_the_smallest():
    d = render("task a start=0.5s dur=120 : A\ntask b start=1s dur=2min : B\n")
    assert (item(d, "a").t0, item(d, "b").t1) == (500, 121000)
    d = mgram.render("gantt\ntask a dur=1.5s : A\ntask b dur=200ms : B\n")
    assert d.layout.axis.unit == "ms" and item(d, "a").t1 == 1500 and d.layout.axis.caption == ["ms"]


def test_every_repeats_a_bar():
    d = render("lane l : L {\n  bar m start=5 dur=2 every=100 count=4 : m\n}\n")
    assert item(d, "m").starts == [5, 105, 205, 305] and len(item(d, "m").boxes) == 4
    assert len([s for s in d.scene.elements if s.kind == "bar"]) == 4


def test_numeric_ticks_are_nice_and_do_not_touch():
    d = render("task a dur=730 : A\n")
    ax = d.layout.axis
    steps = {round(b[0] - a[0], 6) for a, b in zip(ax.ticks, ax.ticks[1:])}
    assert len(steps) == 1 and steps.pop() in (50, 100, 200) and ax.lo == 0 and ax.hi >= 730
    xs = [ax.x(t) for t, _ in ax.ticks]
    assert all(b - a >= width(s, 12) + 10 for a, b, (_, s) in zip(xs, xs[1:], ax.ticks))
    assert d.findings == []


def test_axis_step_and_caption():
    d = render("task a dur=1 : A\n", "gantt\naxis unit=s step=250ms : time in s\n")
    ax = d.layout.axis
    assert [s for _, s in ax.ticks] == ["0", "0.25", "0.5", "0.75", "1"] and ax.caption == ["time in s"]


def test_date_axis_with_weekly_ticks_on_mondays():
    d = mgram.render("gantt\ntask a start=2026-11-18 dur=3w : A\ntask b dur=2d : B\n")
    ax = d.layout.axis
    assert ax.unit == "date" and item(d, "a").t0 == dt.date(2026, 11, 18).toordinal()
    assert item(d, "b").t1 - item(d, "b").t0 == 2
    days = [dt.date.fromordinal(t) for t, _ in ax.ticks]
    assert all(x.weekday() == 0 for x in days) and ax.ticks[0][1] == "23 Nov" and ax.caption == ["2026"]


def test_date_axis_with_month_ticks():
    d = mgram.render("gantt\ntask a start=2026-10-05 end=2027-04-20 : A\n")
    labels = [s for _, s in d.layout.axis.ticks]
    assert labels[0] == "Nov 2026" and "Jan 2027" in labels and "Dec" in labels
    assert d.layout.axis.caption == ["2026–2027"]


def test_chart_fills_the_width_of_its_size():
    for size, w in (("small", 360), ("medium", 720), ("large", 1100)):
        d = render(f"size {size}\ntask a dur=100 : Task\n")
        x0, _, x1, _ = d.scene.bounds()
        assert w - 40 < x1 - x0 + 28 <= w * 1.03 and d.findings == []


def test_size_reports_too_many_rows():
    body = "".join(f"task t{i} dur=10 : Task {i}\n" for i in range(25))
    assert "size" in checks(body)


def test_bar_text_inside_beside_and_short_bars():
    d = render("lane l : L {\n  bar a dur=500 : inside\n  bar b dur=1 : beside\n}\n")
    labels = {l.lines[0]: l for l in d.scene.labels}
    a, b = item(d, "a").boxes[0], item(d, "b").boxes[0]
    assert a[0] < labels["inside"].box[0] and labels["inside"].box[2] < a[2]
    assert labels["beside"].box[0] > b[2] and b[2] - b[0] >= 3
    assert d.findings == []


def test_deps_route_around_bars_and_share_a_trunk():
    d = render("task a dur=10 : A\ntask x start=12 dur=50 : X\ntask b start=20 dur=10 : B\ntask c start=30 dur=10 : C\n"
               "dep a -> b\ndep a -> c\n")
    assert d.findings == [] and {w.kind for w in d.scene.lines} == {"dep"}
    assert d.svg.count('class="arrow-dep"') == 2


def test_dep_into_a_bar_that_starts_at_the_end_enters_from_above():
    d = render("task a dur=100 : A\ntask b dur=100 : B\ndep a -> b\n")
    w = d.scene.lines
    assert d.findings == [] and any(abs(p[0] - q[0]) < 0.5 for v in w for p, q in v.segments())


@pytest.mark.parametrize("body, check", [
    ("lane l : L {\n  bar a dur=10 : a\n  bar b start=5 dur=10 : b\n}", "row-overlap"),
    ("lane l : L {\n  bar a dur=10 every=5 count=3 : a\n}", "row-overlap"),
    ("task a start=10 end=5 : A", "duration"),
    ("task a dur=0 : A", "duration"),
    ("lane l : L {\n  bar a dur=10 : a much too long text\n  bar b dur=100 : b\n}\ntask c dur=600 : C",
     "bar-text"),
    ("task a dur=10 : A\ntask b start=5 dur=10 : B\ndep a -> b", "dep-order"),
])
def test_semantic_checks(body, check):
    found = render(body).findings
    assert check in [f.check for f in found]
    assert all(f.fix for f in found)


def test_row_overlap_names_both_bars():
    (f,) = render("lane l : L {\n  bar a dur=10 : a\n  bar b start=5 dur=10 : b\n}").findings
    assert f.line == 5 and "b overlaps a" in f.message and "after=a" in f.fix


@pytest.mark.parametrize("body, msg", [
    ("task a after=x dur=1 : A", "no task, bar, milestone, marker or window has the id 'x'"),
    ("task a after=b dur=1 : A\ntask b after=a dur=1 : B", "depends on itself: a -> b -> a"),
    ("task a start=0 after=b dur=1\ntask b dur=1", "start= or after=, not both"),
    ("task a start=0 : A", "needs dur="),
    ("task a dur=1 end=3 : A", "dur= or end=, not both"),
    ("bar a dur=1 : A", "belongs in a lane"),
    ("lane l {\n  task a dur=1\n}", "write 'bar'"),
    ("section {\n  section {\n  }\n}", "a section holds"),
    ("marker : x\ntask a dur=1", "needs start="),
    ("window end=3 : x\ntask a dur=1", "needs start="),
    ("window start=0 : x\ntask a dur=1", "needs dur="),
    ("lane l {\n  window start=0 dur=1\n}", "outside sections and lanes"),
    ("task a dur=1 every=10 : A", "every=<duration> and count=<n>"),
    ("task a dur=1 every=10 count=x : A", "count=<n>"),
    ("task a dur=abc : A", "expected a duration"),
    ("task a start=2026-02-30 dur=1 : A", "is not a date"),
    ("task a dur=1 : A\ntext at 1,1 : x", "no 'text at'"),
    ("task a dur=1 : A\ntask b dur=1 : B\ndep a.p -> b", "without ports"),
    ("task a dur=1 : A\nmarker m start=0\ndep a -> m", "is a marker"),
    ("axis unit=y\ntask a dur=1", "expected ms, s, min, h, d or w"),
    ("axis\naxis\ntask a dur=1", "one axis per chart"),
    ("section : x {\n}", "needs a row"),
])
def test_errors(body, msg):
    with pytest.raises(MgramError, match=msg):
        render(body, "gantt\n")


def test_notes_sit_above_the_rows_and_stack_when_they_overlap():
    d = render("task a dur=10 : A\nmarker m start=10 : timeout\nwindow w1 start=0 end=6 : one\n"
               "window w2 start=2 end=10 : two\nwindow w3 start=7 end=9 : three\nmarker s start=1 end=3 : span\n")
    lay = d.layout
    boxes = {l.owner: l.box for l in d.scene.labels}
    assert all(lay.top < boxes[k][1] and boxes[k][3] < lay.rows[0].y for k in ("m", "w1", "w2", "w3", "s"))
    assert boxes["m"][1] == boxes["w1"][1] == boxes["w3"][1] < boxes["w2"][1] < boxes["s"][1]
    assert d.findings == []


def test_dates_and_numbers_do_not_mix():
    with pytest.raises(MgramError, match="the axis has dates"):
        mgram.render("gantt\ntask a start=2026-11-16 dur=1w\ntask b start=3 dur=1\n")
    with pytest.raises(MgramError, match="takes no unit"):
        mgram.render("gantt\naxis unit=ms\ntask a start=2026-11-16 dur=1w\n")
    with pytest.raises(MgramError, match="needs start="):
        mgram.render("gantt\ntask a dur=1w\nmilestone m start=2026-12-01\n")


def test_styles_only():
    svg = render("task a dur=10 : A\nmilestone m : M\nmarker start=5 : x\nmarker start=1 end=3 highlight : y\n"
                 "window start=2 dur=3 : z\n").svg
    body = svg.split("</style>")[1].split("/>", 1)[1]  # after the background
    assert "#" not in body and 'class="task"' in svg and 'class="span-hl"' in svg and 'class="window"' in svg


def test_freeze_catalog_and_help(capsys):
    with pytest.raises(MgramError, match="no placer"):
        mgram.freeze(MS + "task a dur=1 : A\n")
    assert mgram.catalog("gantt").findings == []
    with pytest.raises(SystemExit):
        main(["help", "gantt"])
    out = capsys.readouterr().out
    assert "after=<id>" in out and "every=<duration> count=<n>" in out and "row-overlap" in out
    assert "ports:" not in out and "Grid units" not in out
