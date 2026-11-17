"""Gantt charts and timelines: rows of bars on a time axis of dates or of a unit such as ms."""
from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass, field, replace

from .. import scene as sc
from ..dsl import Group, MultigramError, anonymous
from ..geometry import inset, lbox, num, parallel_gap, rect_ov, rounded, seg_hits
from ..grid import arrow, detail_marker, draw_label
from ..labels import Label, label_size
from ..registry import HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind, highlight
from ..text import width
from ..theme import line_styles

ROW, BAR, SECTION = 28, 20, 24  # row height, bar height, section title row height
INDENT, GUTTER, TICK_GAP = 12, 16, 16
MIN_W, DIAMOND, HEAD, TICK = 3, 6, 12, 6
UNITS = {"ms": 0.001, "s": 1, "min": 60, "h": 3600, "d": 86400, "w": 604800}
VALUE_RE = re.compile(r"^(-?\d+(?:\.\d+)?)(ms|s|min|h|d|w)?$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
AFTER_RE = re.compile(r"^(\w+(?:,\w+)*)(?:([+-])(.+))?$")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
TIMED = ("task", "bar", "milestone", "marker", "window")
NOTES = ("marker", "window")
EPS = 1e-9


@dataclass
class Row:
    label: list
    owner: str
    kind: str  # section, lane, task or milestone
    line: int
    indent: float = 0
    items: list = field(default_factory=list)
    y: float = 0
    h: float = ROW

    @property
    def mid(self):
        return self.y + self.h / 2


@dataclass
class Item:
    el: object  # dsl.Element
    row: Row | None  # None: a marker or a window
    prev: Item | None = None  # the item it follows without start= or after=
    t0: float = 0
    t1: float = 0
    starts: list = field(default_factory=list)
    boxes: list = field(default_factory=list)  # px, one per repetition

    @property
    def point(self):
        return self.el.kind == "milestone" or (self.el.kind == "marker" and not {"dur", "end"} & set(self.el.opts))


@dataclass
class Axis:
    unit: str  # "date", a key of UNITS, or "" for plain numbers
    factor: float  # seconds per axis unit
    caption: list
    step: float | None = None
    lo: float = 0
    hi: float = 1
    px: float = 1
    x0: float = 0
    ticks: list = field(default_factory=list)  # (time, text)

    def x(self, t):
        return self.x0 + (t - self.lo) * self.px

    @property
    def x1(self):
        return self.x(self.hi)

    def fmt(self, t):
        return dt.date.fromordinal(round(t)).isoformat() if self.unit == "date" else f"{num(t, 3)}{self.unit}"


@dataclass
class Layout:
    """What the gantt build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    axis: Axis
    rows: list = field(default_factory=list)
    items: dict = field(default_factory=dict)
    issues: dict = field(default_factory=lambda: {k: [] for k in ("row-overlap", "duration", "bar-text",
                                                                    "dep-order")})
    top: float = 0  # axis line
    bottom: float = 0
    scene: sc.Scene | None = None


# ---------------------------------------------------------------- times

def make_axis(model):
    axes = [e for e in model.elements.values() if e.kind == "axis"]
    if len(axes) > 1:
        raise MultigramError(f"one axis per chart; the first is in line {axes[0].line}", axes[1].line)
    a = axes[0] if axes else None
    timed = [e for e in model.elements.values() if e.kind in TIMED]
    dates = any(DATE_RE.match(str(e.opts.get(k, ""))) for e in timed for k in ("start", "end"))
    unit = a.opts.get("unit") if a else None
    if unit is not None and unit not in UNITS:
        raise MultigramError(f"axis unit={unit}: expected ms, s, min, h, d or w; a chart with dates needs no unit",
                             a.line)
    if unit and dates:
        raise MultigramError("a chart with dates takes no unit; leave out unit=", a.line)
    if dates:
        unit = "date"
    elif not unit:
        found = [m.group(2) for e in timed for k, v in e.opts.items() if k in ("start", "end", "dur", "every", "after")
                 for m in [VALUE_RE.match(str(v).rpartition("+")[2].rpartition("-")[2])] if m and m.group(2)]
        unit = min(found, key=UNITS.get, default="")
    ax = Axis(unit, 86400 if unit == "date" else UNITS.get(unit, 1),
              a.label if a and a.label else [unit] if unit not in ("", "date") else [])
    if a and "step" in a.opts:
        ax.step = value(ax, a.opts["step"], a.line, "step", False)
        if ax.step <= 0:
            raise MultigramError("axis step= must be positive", a.line)
    return ax


def value(ax, tok, line, what, point):
    """A time (point) or a duration in axis units."""
    tok = str(tok)
    if DATE_RE.match(tok) and point:
        try:
            return float(dt.date.fromisoformat(tok).toordinal())
        except ValueError:
            raise MultigramError(f"{what}={tok} is not a date", line) from None
    m = VALUE_RE.match(tok)
    if not m:
        raise MultigramError(f"{what}={tok}: expected a {'time' if point else 'duration'} like 120ms, 1.5s, "
                             f"2min, 1h, 3d, 2w" + (" or a date like 2026-11-15" if point else ""), line)
    if point and ax.unit == "date":
        raise MultigramError(f"{what}={tok}: the axis has dates; write a date like 2026-11-15 or after=<id>", line)
    v = float(m.group(1))
    return v * UNITS[m.group(2)] / ax.factor if m.group(2) else v


def resolve(lay):
    """t0, t1 and the starts of each item; after= and the default start may refer to later items."""
    ax, state, chain, deps = lay.axis, {}, [], {}
    for c in lay.model.connections:
        deps.setdefault(c.b.id, []).append((c.a.id, c.line))

    def end_of(i, line):
        if i not in lay.items:
            raise MultigramError(f"after={i}: no task, bar, milestone, marker or window has the id '{i}'", line)
        timing(lay.items[i])
        return lay.items[i].t1

    def timing(it):
        e, o = it.el, it.el.opts
        if state.get(e.id) == "done":
            return
        if state.get(e.id) == "busy":
            loop = " -> ".join(x.el.id for x in chain[chain.index(it):] + [it])
            raise MultigramError(f"the start of {e.id} depends on itself: {loop}", e.line)
        state[e.id] = "busy"
        chain.append(it)
        flags = [k for k in o if o[k] is True and k not in HIGHLIGHT]
        if flags:
            raise MultigramError(f"{e.kind}: write {', '.join(k + '=...' for k in flags)}", e.line)
        if "start" in o and "after" in o:
            raise MultigramError(f"{e.kind} {e.id}: start= or after=, not both", e.line)
        if "start" in o:
            t0 = value(ax, o["start"], e.line, "start", True)
        elif "after" in o:
            m = AFTER_RE.match(o["after"])
            if not m:
                raise MultigramError(f"after={o['after']}: expected after=<id>, after=<id>,<id> or after=<id>+5ms",
                                     e.line)
            off = value(ax, m.group(3), e.line, "after", False) * (-1 if m.group(2) == "-" else 1) if m.group(2) else 0
            t0 = max(end_of(i, e.line) for i in m.group(1).split(",")) + off
        elif e.id in deps:
            t0 = max(end_of(i, n) for i, n in deps[e.id])
        elif it.prev:
            timing(it.prev)
            t0 = it.prev.t1
        elif ax.unit == "date" or e.kind in NOTES:
            raise MultigramError(f"{e.kind} {'' if anonymous(e) else e.id + ' '}needs start= or after=<id>", e.line)
        else:
            t0 = 0.0
        if it.point:
            t1 = t0
        elif "dur" in o and "end" in o:
            raise MultigramError(f"{e.kind} {e.id}: dur= or end=, not both", e.line)
        elif "dur" in o or "end" in o:
            t1 = t0 + value(ax, o["dur"], e.line, "dur", False) if "dur" in o else value(ax, o["end"], e.line, "end",
                                                                                          True)
            if t1 <= t0 + EPS:
                lay.issues["duration"].append((e.line, f"{e.kind} {e.id} ends at {ax.fmt(t1)}, not after its start "
                                               f"{ax.fmt(t0)}", "make dur= positive, or end= later than the start"))
        else:
            raise MultigramError(f"{e.kind} {e.id} needs dur=<duration> or end=<time>", e.line)
        it.t0, it.t1, it.starts = t0, max(t1, t0), [t0]
        if "every" in o or "count" in o:
            if not ("every" in o and "count" in o) or not str(o["count"]).isdigit() or int(o["count"]) < 1:
                raise MultigramError(f"{e.kind} {e.id}: a repeated bar takes every=<duration> and count=<n>, "
                                     "n at least 1", e.line)
            every = value(ax, o["every"], e.line, "every", False)
            if every <= 0:
                raise MultigramError(f"every={o['every']} must be positive", e.line)
            it.starts = [t0 + k * every for k in range(int(o["count"]))]
        chain.pop()
        state[e.id] = "done"

    for it in lay.items.values():
        timing(it)


# ---------------------------------------------------------------- rows

def rows(lay):
    model, kids = lay.model, {}
    for u in [*model.groups.values(), *model.elements.values()]:
        kids.setdefault(u.parent if isinstance(u, Group) else u.group, []).append(u)
    last = None  # the task or milestone before, which a row without start= follows

    def add(e, row, prev):
        it = Item(e, row, prev)
        lay.items[e.id] = it
        if row:
            row.items.append(it)
        return it

    def walk(pid, parent):
        nonlocal last
        prev = None
        for u in sorted(kids.get(pid, []), key=lambda u: u.line):
            inside = f"inside {parent.kind} (line {parent.line})" if parent else ""
            if isinstance(u, Group):
                if parent and (u.kind == "section" or parent.kind == "lane"):
                    raise MultigramError(f"{u.kind} {inside}: a section holds tasks, lanes and milestones, a lane "
                                         "holds bars and milestones", u.line)
                lay.rows.append(Row(u.label, u.id, u.kind, u.line, INDENT if parent else 0))
                walk(u.id, u)
            elif u.kind in ("axis", *NOTES):
                if parent:
                    raise MultigramError(f"{u.kind} {inside}: write it outside sections and lanes", u.line)
                if u.kind in NOTES:
                    add(u, None, None)
            elif parent and parent.kind == "lane":
                if u.kind == "task":
                    raise MultigramError("a lane holds bars and milestones; write 'bar' (a task has a row of its "
                                         "own)", u.line)
                prev = add(u, lay.rows[-1], prev)
            elif u.kind == "bar":
                raise MultigramError("a bar belongs in a lane { }; a task has a row of its own", u.line)
            else:
                row = Row(u.label or ([] if anonymous(u) else [u.id]), u.id, u.kind, u.line, INDENT if parent else 0)
                lay.rows.append(row)
                last = add(u, row, last)

    walk(None, None)
    if not any(it.row for it in lay.items.values()):
        raise MultigramError("a gantt chart needs a row: 'task <id> start=0 dur=10 : label' or 'lane : label { bar "
                             "... }'", 1)


# ---------------------------------------------------------------- axis

def numeric_ticks(ax, lo, hi, w, theme):
    span = (hi - lo) or 1
    e = math.floor(math.log10(span)) - 3
    steps = [ax.step] if ax.step else [m * 10.0 ** k for k in range(e, e + 6) for m in (1, 2, 5)]
    for step in steps:
        a, b = math.floor(lo / step + EPS), math.ceil(hi / step - EPS)
        b = max(b, a + 1)
        px = w / ((b - a) * step)
        if step * px < width(num(b * step + 0.0, 6), theme.font_size) + TICK_GAP and step != steps[-1]:
            continue  # the last tick alone does not fit
        ticks = [(k * step, num(k * step + 0.0, 6)) for k in range(a, b + 1)]
        if step * px >= max(width(s, theme.font_size) for _, s in ticks) + TICK_GAP or step == steps[-1]:
            return a * step, b * step, px, ticks


def date_ticks(ax, lo, hi, w, theme):
    lo, hi = math.floor(lo), max(math.ceil(hi), math.floor(lo) + 1)
    px, day = w / (hi - lo), dt.date.fromordinal
    steps = [("d", round(ax.step))] if ax.step else [("d", 1), ("d", 2), ("w", 7), ("w", 14), ("m", 1), ("m", 3),
                                                     ("m", 6), ("m", 12)]
    for kind, n in steps:
        if kind == "m":
            d, ts = day(lo).replace(day=1), []
            while d.toordinal() <= hi:
                if d.toordinal() >= lo and (d.month - 1) % n == 0:
                    ts.append(d.toordinal())
                d = (d + dt.timedelta(days=32)).replace(day=1)
        else:
            first = lo + (-(lo - 1) % 7 if kind == "w" else 0)
            ts = list(range(first, hi + 1, max(n, 1)))
        ticks = [(t, str(day(t).year) if n == 12 else f"{MONTHS[day(t).month - 1]}"
                  + (f" {day(t).year}" if i == 0 or day(t).month == 1 else "") if kind == "m"
                  else f"{day(t).day} {MONTHS[day(t).month - 1]}") for i, t in enumerate(ts)]
        need = max((width(s, theme.font_size) for _, s in ticks), default=0) + TICK_GAP
        if len(ts) >= 2 and min(b - a for a, b in zip(ts, ts[1:])) * px >= need or (kind, n) == steps[-1]:
            return lo, hi, px, ticks


def scale(lay, label_w):
    """Axis domain, ticks and px per unit so that the chart fills the width of the size setting."""
    ax, theme = lay.axis, lay.theme
    times = [t for it in lay.items.values() for s in it.starts for t in (s, s + it.t1 - it.t0)]
    lo, hi = min(times), max(times)
    if hi - lo < EPS:
        hi = lo + 1
    cap = label_size(ax.caption, theme, False)[0]
    avail, left, right = theme.sizes[lay.model.size][0] - 2 * theme.pad - 2, label_w + GUTTER, 0
    for _ in range(3):
        ax.x0 = left
        ax.lo, ax.hi, ax.px, ax.ticks = (date_ticks if ax.unit == "date" else numeric_ticks)(
            ax, lo, hi, max(160, avail - left - right), theme)
        half = [width(s, theme.font_size) / 2 for _, s in ax.ticks]
        right = max([0] + [ax.x(t) + h - ax.x1 for (t, _), h in zip(ax.ticks, half)])
        if ax.ticks:
            left = max(label_w + GUTTER, (cap + 10 if cap else 0) + half[0] - (ax.x(ax.ticks[0][0]) - ax.x0))
    if ax.unit == "date" and not ax.caption:
        years = sorted({dt.date.fromordinal(round(t)).year for t in (ax.lo, ax.hi - 1)})
        ax.caption = ["–".join(map(str, years))]


# ---------------------------------------------------------------- scene

@dataclass
class Note:
    it: Item
    label: tuple | None  # box of the text
    bracket: float | None = None  # y of the bracket of a window

    @property
    def foot(self):
        """Where the marker line or span begins below the note."""
        return (self.bracket if self.bracket is not None else self.label[3]) + 2


def band(lay, y):
    """Marker labels and windows between the axis and the rows: each at the highest y where it touches no note
    placed before it: marker lines on top, then windows, then shaded spans, which reach down from their label.
    Returns the notes and the y below the band."""
    ax, theme, notes, taken = lay.axis, lay.theme, [], []
    for it in sorted((it for it in lay.items.values() if not it.row), key=lambda it: 0 if it.point else 1 if it.el.kind == "window" else 2):
        window = it.el.kind == "window"
        if not (it.el.label or window):
            continue
        a, b = ax.x(it.t0), ax.x(it.t1)
        w, h = label_size(it.el.label, theme, False) if it.el.label else (0, 0)
        x = min(max((a + b) / 2 - w / 2, ax.x0 - GUTTER), ax.x1 + GUTTER - w)
        tall = h + (TICK + 3 if window else 0)
        box = (min(x, a) - 4, y + 2, max(x + w, b) + 4, y + 2 + tall)
        while hit := [t for t in taken if rect_ov(box, t, 0)]:
            top = max(t[3] for t in hit) + 2
            box = (box[0], top, box[2], top + tall)
        taken.append(box)
        notes.append(Note(it, lbox(x, box[1], w, h) if it.el.label else None, box[1] + h + 2 if window else None))
    return notes, max((t[3] + 6 for t in taken), default=y)


def boxes(lay):
    for it in lay.items.values():
        if not it.row:
            continue
        mid, ax = it.row.mid, lay.axis
        for s in it.starts:
            x0 = ax.x(s)
            it.boxes.append((x0 - DIAMOND, mid - DIAMOND, x0 + DIAMOND, mid + DIAMOND) if it.point else
                            (x0, mid - BAR / 2, max(ax.x(s + it.t1 - it.t0), x0 + MIN_W), mid + BAR / 2))


def clusters(lay):
    """Shapes for the checks: the bars and milestones of a row that lie closer than min_space form one."""
    out, seen = [], {}
    for r in lay.rows:
        group = []
        for b, it in sorted(((b, it) for it in r.items for b in it.boxes), key=lambda p: p[0][0]):
            if group and b[0] - group[-1][0][2] < lay.theme.min_space:
                g = group[-1][0]
                group[-1][0] = (g[0], min(g[1], b[1]), max(g[2], b[2]), max(g[3], b[3]))
                group[-1][2] = group[-1][2] or it.el.opts.get("detail")
            else:
                group.append([b, it, it.el.opts.get("detail")])
        for b, it, link in group:
            seen[it.el.id] = seen.get(it.el.id, 0) + 1
            name = it.el.id + (f" #{seen[it.el.id]}" if seen[it.el.id] > 1 else "")
            out.append(sc.Shape(name, it.el.kind, b, it.el.line, link=link))
    return out


def overlaps(lay):
    for r in lay.rows:
        bars = sorted((s, s + it.t1 - it.t0, it) for it in r.items if not it.point for s in it.starts)
        seen, end = set(), None
        for s, t, it in bars:
            if end and s < end[0] - EPS and (end[1].el.id, it.el.id) not in seen:
                a, b = end[1].el.id, it.el.id
                seen.add((a, b))
                lay.issues["row-overlap"].append(
                    (it.el.line, f"the bars of {a} overlap: every= is shorter than dur=", "make every= longer "
                     "than dur=, or shorten dur=") if a == b else
                    (it.el.line, f"bar {b} overlaps {a} in its row ({a} ends at {lay.axis.fmt(end[0])})",
                     f"start {b} with after={a}, move it to a row of its own, or shorten {a}"))
            if not end or t > end[0]:
                end = (t, it)


def routes(lay, shapes, labels):
    """A path per dep from the end of a to the start of b: a drop from a, or a vertical just before b, or
    around through the gap between two rows."""
    space, out = lay.theme.min_space, []
    for c in lay.model.connections:
        if c.a.port or c.b.port or c.vias or c.label:
            raise MultigramError("write 'dep <a> -> <b>' without ports, via or label", c.line)
        a, b = (lay.items.get(r.id) for r in (c.a, c.b))
        for r, it in ((c.a, a), (c.b, b)):
            if it is None or not it.row:
                what = f"{r.id} is a {it.el.kind}" if it else f"no element has the id '{r.id}'"
                raise MultigramError(f"dep ends at a task, bar or milestone; {what}", c.line)
        if b.t0 < a.t1 - EPS:
            lay.issues["dep-order"].append((c.line, f"dep {a.el.id} -> {b.el.id} points back in time: {b.el.id} "
                                            f"starts at {lay.axis.fmt(b.t0)}, before {a.el.id} ends at "
                                            f"{lay.axis.fmt(a.t1)}", f"start {b.el.id} with after={a.el.id}, or "
                                            "remove the dep"))
        (ax0, ay0, ax1, ay1), (bx, by0, _, by1) = a.boxes[0], b.boxes[0]
        ya, yb = (ay0 + ay1) / 2, (by0 + by1) / 2
        if a.row is b.row:
            if bx - ax1 >= HEAD + 2:
                out.append((c, [(ax1, ya), (bx, yb)]))
            continue
        down = yb > ya
        edge, gy = (ay1, b.row.y) if down else (ay0, b.row.y + b.row.h)
        xd = ax1 - (DIAMOND if a.point else min(4, (ax1 - ax0) / 2))
        cands = [[(xd, edge), (xd, yb), (bx, yb)]] if bx - xd >= HEAD + 2 else []
        bx1, near = b.boxes[0][2], by0 if down else by1
        if b.point and ax0 - 0.5 <= (bx + bx1) / 2 <= ax1 + 0.5:
            cands.append([((bx + bx1) / 2, edge), ((bx + bx1) / 2, near)])
        elif not b.point and max(ax1, bx) + 6 <= bx1 - 3:
            cands.append([(ax1, ya), (max(ax1, bx) + 6, ya), (max(ax1, bx) + 6, near)])
        cands += [[(ax1, ya), (x, ya), (x, yb), (bx, yb)] for x in range(int(bx - HEAD), int(ax1 + 8) - 1, -4)]
        cands.append([(xd, edge), (xd, gy), (bx - HEAD, gy), (bx - HEAD, yb), (bx, yb)])
        taken = [(p, q) for d, pts in out if d.a.id != c.a.id for p, q in zip(pts, pts[1:])]

        def hits(pts):
            segs = list(zip(pts, pts[1:]))
            boxes = [inset(s.box, 1.5) for s in shapes] + [inset(l.box, -2) for l in labels]
            return sum(seg_hits(p, q, b) for p, q in segs for b in boxes) + sum(
                (g := parallel_gap(p, q, u, v)) is not None and g < space for p, q in segs for u, v in taken)

        out.append((c, min(cands, key=hits)))
    return out


def wires(paths):
    """Each stretch that the dep paths cover as one Wire, so that shared trunks are not lines on top of
    each other."""
    runs = {}
    for c, pts in paths:
        for p, q in zip(pts, pts[1:]):
            h = abs(p[1] - q[1]) < 0.5
            key = (h, round(p[1] if h else p[0], 1))
            runs.setdefault(key, []).append((min(p[0 if h else 1], q[0 if h else 1]),
                                             max(p[0 if h else 1], q[0 if h else 1]), c))
    out = []
    for (h, k), spans in sorted(runs.items()):
        merged = []
        for lo, hi, c in sorted(spans, key=lambda s: s[:2]):
            if merged and lo < merged[-1][1] - 0.01:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi, c])
        out += [sc.Wire(c.name, c.kind, [(lo, k), (hi, k)] if h else [(k, lo), (k, hi)], c.line,
                        (c.a.id, c.b.id)) for lo, hi, c in merged]
    return out


def texts(lay, shapes, labels):
    """Bar text inside the bar when it fits, else beside its first bar; milestone text beside it."""
    ax, theme = lay.axis, lay.theme
    for r in lay.rows:
        if r.kind != "lane":
            continue
        row = [s.box for s in shapes if abs((s.box[1] + s.box[3]) / 2 - r.mid) < 1]
        for it in r.items:
            if not it.el.label:
                continue
            w, h = label_size(it.el.label, theme, False)
            for k, (x0, y0, x1, y1) in enumerate(it.boxes):
                mark = 14 if it.el.opts.get("detail") and not k else 0
                if not it.point and w + 8 + mark <= x1 - x0 and h <= BAR:
                    owner = next(s.id for s in shapes if s.box[0] <= x0 + 0.01 and x1 <= s.box[2] + 0.01
                                 and s.box[1] <= y0 + 0.01 and y1 <= s.box[3] + 0.01)
                    labels.append(Label(lbox((x0 + x1 - mark) / 2 - w / 2, r.mid - h / 2, w, h), it.el.label,
                                        "middle", "", False, it.el.id, it.el.line, owner))
                    continue
                if k:
                    continue
                for x in (x1 + 5, x0 - 5 - w):
                    box = lbox(x, r.mid - h / 2, w, h)
                    if (ax.x0 - 0.5 <= box[0] and box[2] <= ax.x1 + 0.5
                            and not any(rect_ov(inset(box, -3), b, 0) for b in row)
                            and not any(rect_ov(box, l.box, 0) for l in labels)):
                        labels.append(Label(box, it.el.label, "start", "", False, it.el.id, it.el.line))
                        break
                else:
                    lay.issues["bar-text"].append((it.el.line, f"the text '{' '.join(it.el.label)}' of {it.el.kind} "
                                                   f"{it.el.id} fits neither inside nor beside it",
                                                   "shorten the text, write a larger size, or move the "
                                                   f"{it.el.kind} with its text to a lane of its own"))


def marked(cls, opts):
    return cls + "-hl" if "highlight" in opts else cls


def build(model, dtype, theme, title="diagram"):
    if model.texts:
        raise MultigramError("a gantt chart takes no 'text at'; write a marker", model.texts[0].line)
    lay = Layout(model, dtype, theme, make_axis(model))
    rows(lay)
    resolve(lay)
    lh, ax = theme.line_height, lay.axis
    lay.top = lh + 8
    sizes = [label_size(r.label, theme, r.kind == "section") for r in lay.rows]
    scale(lay, max(r.indent + w for r, (w, _) in zip(lay.rows, sizes)))
    notes, y = band(lay, lay.top + 4)
    for r, (_, h) in zip(lay.rows, sizes):
        r.y, r.h = y, SECTION if r.kind == "section" else max(ROW, h + 8)
        y += r.h
    lay.bottom = y + 4
    boxes(lay)
    overlaps(lay)
    scene, labels = sc.Scene(title, model.size, model.size_line), []
    x1 = ax.x1
    foot = {n.it.el.id: n.foot for n in notes}
    markers = [it for it in lay.items.values() if it.el.kind == "marker"]
    for m in markers:
        if not m.point:
            scene.add(sc.Rect(ax.x(m.t0), foot.get(m.el.id, lay.top), ax.x(m.t1), lay.bottom,
                              marked("span", m.el.opts), line=m.el.line))
    for t, s in ax.ticks:
        x, w = ax.x(t), width(s, theme.font_size)
        scene.add(sc.Polyline([(x, lay.top), (x, lay.bottom)], "grid"), sc.Polyline([(x, lay.top - 4),
                                                                                     (x, lay.top)], "axis"))
        labels.append(Label(lbox(x - w / 2, lay.top - 6 - lh, w, lh), [s], "middle", "muted", False, "axis", 1))
    if ax.caption:
        w, _ = label_size(ax.caption[:1], theme, False)
        labels.append(Label(lbox(0, lay.top - 6 - lh, w, lh), ax.caption[:1], "start", "muted", False, "axis", 1))
    scene.add(sc.Polyline([(ax.x0, lay.top), (x1, lay.top)], "axis"),
              *(sc.Polyline([(0, r.y), (x1, r.y)], "rule", r.line) for r in lay.rows[1:] if r.kind == "section"),
              *(sc.Polyline([(ax.x(m.t0), foot.get(m.el.id, lay.top)), (ax.x(m.t0), lay.bottom)],
                            marked("marker", m.el.opts), m.el.line) for m in markers if m.point))
    for n in notes:
        o = n.it.el.opts
        if n.bracket is not None:
            a, b, yb = ax.x(n.it.t0), ax.x(n.it.t1), n.bracket
            scene.add(sc.Polyline([(a, yb + TICK), (a, yb), (b, yb), (b, yb + TICK)], marked("window", o),
                                  n.it.el.line))
        if n.label:
            labels.append(Label(n.label, n.it.el.label, "middle", "hl-text" if "highlight" in o else
                                "muted" if n.it.el.kind == "marker" else "", False, n.it.el.id, n.it.el.line))
    scene.extents.append((ax.x0, lay.top, x1, lay.bottom))
    for r in lay.rows:
        if r.label:
            w, h = label_size(r.label, theme, r.kind == "section")
            labels.append(Label(lbox(r.indent, r.mid - h / 2, w, h), r.label, "start", "", r.kind == "section",
                                r.owner, r.line))
        for it in r.items:
            cls = highlight("milestone" if it.point else "task", it.el.opts)
            for b in it.boxes:
                if it.point:
                    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                    scene.add(sc.Polygon([(cx, b[1]), (b[2], cy), (cx, b[3]), (b[0], cy)], cls, it.el.line))
                else:
                    scene.add(sc.Rect(*b, cls, 2, line=it.el.line))
            if it.el.opts.get("detail"):
                scene.add(*detail_marker(it.boxes[0], line=it.el.line))
    scene.elements = clusters(lay)
    texts(lay, scene.elements, labels)
    paths = routes(lay, scene.elements, labels)
    for c, pts in paths:
        d = rounded(pts, theme.corner_radius, (0, HEAD))
        scene.add(sc.Path(d, "line-dep", c.line) if d else sc.Polyline(pts, "line-dep", c.line),
                  replace(arrow(pts[-2], pts[-1], "arrow-dep", True), line=c.line))
    scene.lines = wires(paths)
    for l in labels:
        draw_label(scene, l, theme)
    lay.scene = scene
    return scene, lay


# ---------------------------------------------------------------- registry

def issues(name):
    return lambda lay: lay.issues[name]


CHECKS = [
    Check("row-overlap", "two bars of one row overlap in time", issues("row-overlap")),
    Check("duration", "a bar that ends before or at its start", issues("duration")),
    Check("bar-text", "a bar text that fits neither inside its bar nor beside it", issues("bar-text")),
    Check("dep-order", "a dep whose target starts before its source ends", issues("dep-order")),
]

START = {"start": "start time; default: the latest end of the deps into it, else the end of the bar before it in "
                  "its lane or of the task before it, else 0",
         "after": "start at the end of <id>, or of the latest of <id>,<id>; an offset may follow: after=wake+5ms"}
SPAN = {"dur": "duration, e.g. 120ms, 1.5s, 3d, 2w", "end": "end time, instead of dur="}
REPEAT = {"every": "repeat the bar with this period, e.g. every=10s", "count": "number of bars with every="}

ELEMENTS = [
    ElementKind("axis", None, "The time axis, at most one: unit= of a numeric axis (default: the smallest unit in "
                "the times, none for plain numbers), step= between ticks (default: chosen to fit); the label is "
                "the caption. A chart whose times are dates gets a calendar axis.", "axis",
                {"unit": "ms, s, min, h, d or w", "step": "distance of the ticks, e.g. step=50ms or step=7d"},
                anonymous=True),
    ElementKind("task", None, "A row with one bar (or several with every=); the label is the row label.", "task",
                {**START, **SPAN, **REPEAT, **HIGHLIGHT}, anonymous=True),
    ElementKind("bar", None, "A bar inside a lane; the label is the text inside the bar, or beside it when it "
                "does not fit.", "bar", {**START, **SPAN, **REPEAT, **HIGHLIGHT}, anonymous=True),
    ElementKind("milestone", None, "A point in time, drawn as a diamond: a row of its own with the label at the "
                "left, or inside a lane with the label beside it.", "milestone", {**START, **HIGHLIGHT}, anonymous=True),
    ElementKind("marker", None, "A dashed line at a time across all rows, or with dur= or end= a shaded span; "
                "the label sits above the rows.", "marker", {"start": "time of the line, or start of the span",
                                                             "after": START["after"], **SPAN, **HIGHLIGHT},
                anonymous=True),
    ElementKind("window", None, "A bracket over a duration above the rows, e.g. an interval or a timeout; the "
                "label sits above the bracket. Windows that do not overlap share a line.", "window",
                {"start": "start of the bracket", "after": START["after"], **SPAN, **HIGHLIGHT}, anonymous=True),
]

CONNECTIONS = [ConnectionKind("dep", "dependency: an arrow from the end of a to the start of b")]

GROUPS = [GroupKind("section", "rows under a title; the label is the title", anonymous=True),
          GroupKind("lane", "one row with several bars and milestones; the label is the row label",
                    anonymous=True)]

STYLES = {
    **line_styles("dep", "fg", 1.2),
    "task": "fill:{surface};stroke:{fg};stroke-width:1.2",
    "milestone": "fill:{fg};stroke:{fg};stroke-width:1;stroke-linejoin:round",
    "axis": "fill:none;stroke:{muted};stroke-width:1",
    "grid": "fill:none;stroke:{line};stroke-width:0.6",
    "rule": "fill:none;stroke:{line};stroke-width:1",
    "marker": "fill:none;stroke:{muted};stroke-width:1.2;stroke-dasharray:4 3",
    "marker-hl": "fill:none;stroke:{highlight};stroke-width:1.5;stroke-dasharray:4 3",
    "span": "fill:{line};fill-opacity:0.25;stroke:none",
    "span-hl": "fill:{highlight-fill};fill-opacity:0.5;stroke:none",
    "window": "fill:none;stroke:{fg};stroke-width:1",
    "window-hl": "fill:none;stroke:{highlight};stroke-width:1.5",
    "hl-text": "fill:{highlight}",
}

SYNTAX = """\
axis [unit=ms|s|min|h|d|w] [step=<duration>] [: caption]    optional
task [<id>] <timing> [: row label]                a row with one bar
lane [<id>] [: row label] {     ... bars and milestones ...     }
bar [<id>] <timing> [: text]                      inside a lane
milestone [<id>] [start=<time>|after=<id>] [: label]
marker [<id>] start=<time>|after=<id> [dur=<duration>|end=<time>] [highlight] [: label]
window [<id>] start=<time>|after=<id> dur=<duration>|end=<time> [highlight] [: label]
section [: title] {     ... tasks, lanes, milestones ...     }
dep <a> -> <b>                                    arrow from the end of a to the start of b
timing: [start=<time>|after=<id>[,<id>][+<duration>]] dur=<duration>|end=<time> [every=<duration> count=<n>]
times: 2026-11-15 or a number with a unit: 120ms, 1.5s, 2min, 1h, 3d, 2w; a plain number is in the
  axis unit (days on a calendar axis); end= is exclusive: a date means the start of that day"""

EXAMPLE = """\
gantt
# Sensor node: one measurement and upload, in ms after the RTC wake-up
axis unit=ms
section : Sensor node {
  lane mcu : MCU {
    bar wake dur=10 : wake
    bar read after=conv dur=15 : read
    bar sleep after=up dur=40 : sleep
  }
  task conv after=wake dur=120 : SHT40 conversion
}
section : Radio {
  lane radio : BLE radio {
    bar adv after=read dur=20 every=100 count=3 : advertise
    bar up start=375 dur=80 : upload
    milestone done : stored
  }
  milestone conn start=370 : connected
}
dep wake -> conv
dep read -> adv
marker after=read dur=100 : adv interval
marker start=500 highlight : timeout
window after=wake end=375 : idle radio
"""

DOC = """\
Gantt charts and timelines: one row per task or lane, bars on a time axis of
calendar dates or of numbers in a unit (ms, s, min, h, d, w). There is no `at`
and no placer: the source order is the order of the rows, and the times place
the bars. The chart fills the width of its size setting; the tick distance is
chosen so that the tick labels do not touch.

A task is a row with one bar, a lane is a row with several bars and
milestones. A bar starts at start=, at the end of another bar with after=, at
the latest end of the deps that point to it, or else at the end of the bar
before it in its lane (of the task before it, for a task). every= with count=
repeats a bar, e.g. a measurement every 10 s; after= and dep refer to the
first bar of a repeated one. A bar is at least 3 px wide, so short bars stay
visible on a long axis. A marker is a dashed line or a shaded span across all
rows; a window is a bracket over a duration, e.g. a timeout. The labels of
markers and windows sit in a band between the axis and the rows; a note that
overlaps one before it goes one line lower. A dep is an arrow from the end of
a bar to the start of another.

Size: a row takes 28 px, a section title 24 px, the axis about 30 px, each
line of marker labels 17 px and each line of windows 26 px. Size small (360 x 300 px) holds about 8 rows,
medium (720 x 540 px) about 16, tall (720 x 1000 px) about 33. Split a longer
chart by phase or subsystem."""

TYPE = DiagramType("gantt", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, build=build, example=EXAMPLE,
                   syntax=SYNTAX, flags={}, styles=STYLES, element_options={}, connection_options={})
