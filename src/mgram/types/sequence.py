# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""UML sequence diagrams: participants in columns, messages in rows, both in the order of the source."""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import scene as sc
from ..dsl import Connection, Group, MgramError
from ..geometry import inset, lbox, rect_ov
from ..grid import arrow, detail_marker, draw_label, open_arrow
from ..labels import Label, label_size, slide
from ..refs import claim
from ..registry import HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind, highlight
from ..text import width
from ..theme import line_styles

BAR, STEP = 10, 5  # width of an activation bar; offset of a nested bar
GAP = 10  # air below each row
MARGIN = 12  # a label to the ends of its arrow; a frame border to a lifeline
LOOP_W, LOOP_H = 28, 14  # self-message
PAD = 8  # a frame around its content
TAB = 20  # height of the operator tab of a fragment
MIN_ARROW = 50

PARTICIPANTS = ("participant", "actor", "store", "lane", "human")  # lane, human: ceremony
FIGURES = ("actor", "human")
MESSAGES = ("call", "send", "reply", "msg")
SECTIONS = {"alt": "else", "par": "and"}


@dataclass
class Lane:
    el: object  # dsl.Element
    w: float  # head
    h: float
    label: list
    x: float = 0


@dataclass
class Frag:
    group: object  # dsl.Group
    top: float
    snap: list  # activation stacks at the start
    bottom: float = 0
    seps: list = field(default_factory=list)  # (y, dsl.Element) of each else / and
    rows: list = field(default_factory=lambda: [0])  # content per section
    kids: list = field(default_factory=list)
    lo: tuple = ()  # (lane, offset) of the left and right border
    hi: tuple = ()
    box: tuple = ()

    @property
    def guards(self):
        return [self.group.label] + [e.label or (["else"] if e.kind == "else" else []) for _, e in self.seps]


@dataclass
class Row:
    src: object  # dsl.Connection or dsl.Element
    kind: str
    cols: tuple  # message: (sender, receiver); note and ref: first and last lane
    y: float  # arrow, or top of the box
    h: float  # label or box height
    label: list
    frag: Frag | None
    w: float = 0  # label or box width
    side: str = ""  # note: left, right or over
    lo: tuple = ()
    hi: tuple = ()

    @property
    def name(self):
        return f"{self.kind} {self.src.a} -> {self.src.b} (line {self.src.line})"


@dataclass
class Bar:
    lane: int
    level: int
    y0: float
    y1: float | None
    caller: int
    line: int


@dataclass
class Layout:
    """What the sequence build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    lanes: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    bars: list = field(default_factory=list)
    frags: list = field(default_factory=list)  # inner fragments first
    issues: dict = field(default_factory=lambda: {"reply": [], "no-reply": []})
    need: list = field(default_factory=list)  # (lane, lane, px): further column gaps
    zones: list = field(default_factory=list)
    end: float = 0
    scene: sc.Scene | None = None

    def edges(self, i, y):
        """Offsets of the outermost activation bars of lane i at y, to the left and right of its lifeline."""
        levels = [b.level for b in self.bars if b.lane == i and b.y0 <= y <= b.y1]
        return (BAR / 2, BAR / 2 + STEP * max(levels)) if levels else (0, 0)

    def id(self, i):
        return self.lanes[i].el.id


# ---------------------------------------------------------------- rows: source order, activations

def lanes(model, theme):
    out, heads = [], [e for e in model.elements.values() if e.kind in PARTICIPANTS]
    if not heads:
        raise MgramError("a sequence diagram needs a participant: 'participant <id> [: label]'", 1)
    for e in heads:
        if e.at:
            raise MgramError(f"{e.kind} {e.id}: a sequence diagram takes no 'at'; the source order is the "
                                 "layout", e.line)
        if e.group:
            raise MgramError(f"{e.kind} {e.id}: declare participants outside fragments", e.line)
        lines = e.label or [e.id]
        w, h = label_size(lines, theme, True)
        if e.kind in FIGURES:
            out.append(Lane(e, max(w, 24), h + 34, lines))
        else:
            out.append(Lane(e, max(w + 20, 70), h + (24 if e.kind == "store" else 12), lines))
    boxes = max((l.h for l in out if l.el.kind not in FIGURES), default=0)
    for l in out:  # boxes of one height
        if l.el.kind not in FIGURES:
            l.h = boxes
    return out


def walk(lay):
    model, theme, lh = lay.model, lay.theme, lay.theme.line_height
    col = {l.el.id: i for i, l in enumerate(lay.lanes)}
    kids = {}
    for u in [*model.connections, *model.groups.values(),
              *(e for e in model.elements.values() if e.kind not in PARTICIPANTS)]:
        kids.setdefault(u.parent if isinstance(u, Group) else u.group, []).append(u)
    stacks = [[] for _ in lay.lanes]
    y = max(l.h for l in lay.lanes) + 14
    count = 0

    def lane(i, line):
        if i not in col:
            raise MgramError(f"'{i}' is not a participant", line)
        return col[i]

    def add(row):
        lay.rows.append(row)
        if row.frag:
            row.frag.rows[-1] += 1

    def message(c, frag):
        nonlocal y, count
        if c.a.port or c.b.port or c.vias:
            raise MgramError(f"a message names two participants: '{c.kind} <a> -> <b> [: label]'", c.line)
        a, b = lane(c.a.id, c.line), lane(c.b.id, c.line)
        label = list(c.label)
        if "numbered" in model.flags and label:
            count += 1
            label[0] = f"{count}. {label[0]}"
        w, h = label_size(label, theme, False)
        r = Row(c, c.kind, (a, b), y + (h + 3 if h else 4), h, label, frag, w)
        y = r.y + (LOOP_H if a == b else 0) + GAP
        add(r)
        activate(r)

    def activate(r):
        a, b = r.cols
        if r.kind == "call" and a == b:  # on an idle lifeline, one bar holds both ends of the loop
            y0 = r.y + LOOP_H - 6 if stacks[a] else r.y - 4
            lay.bars.append(Bar(a, len(stacks[a]), y0, r.y + LOOP_H + 8, a, r.src.line))
        elif r.kind == "call":
            stacks[b].append(Bar(b, len(stacks[b]), r.y, None, a, r.src.line))
            lay.bars.append(stacks[b][-1])
        elif r.kind == "reply":
            top = stacks[a][-1] if stacks[a] else None
            if top and top.caller == b:
                stacks[a].pop()
                top.y1 = max(top.y1 or r.y, r.y)
                return
            msg = (f"{r.name} answers no call: the open call on {lay.id(a)} comes from {lay.id(top.caller)} "
                   f"(line {top.line})" if top else f"{r.name} answers no call: {lay.id(a)} has no open call")
            lay.issues["reply"].append((r.src.line, msg, f"write 'call {lay.id(b)} -> {lay.id(a)}' before it, or "
                                        "use send for a message that answers nothing"))

    def close_section(f, last=False):
        """A call inside a branch gets its reply in that branch; the next branch starts from the same calls."""
        for s, before in zip(stacks, f.snap):
            for bar in [b for b in s if all(b is not o for o in before)]:
                unanswered(bar, y, f.group.kind)
                s.remove(bar)
        if not last:
            stacks[:] = [list(s) for s in f.snap]

    def element(e, frag):
        nonlocal y
        if e.at:
            raise MgramError(f"{e.kind}: a sequence diagram takes no 'at'; the source order is the layout",
                                 e.line)
        if e.kind in SECTIONS.values():
            if frag is None or SECTIONS.get(frag.group.kind) != e.kind:
                owner = next(k for k, v in SECTIONS.items() if v == e.kind)
                raise MgramError(f"'{e.kind}' starts a branch directly inside {owner} {{ }}", e.line)
            close_section(frag)
            frag.seps.append((y, e))
            frag.rows.append(0)
            y += 6 + lh + 8 if frag.guards[-1] else 6
            return
        if e.kind in ("note", "ref"):
            if not e.label:
                raise MgramError(f"{e.kind} needs a label: '{e.kind} over=<id> : text'", e.line)
            side, cols = targets(e)
            w, h = label_size(e.label, theme, False)
            w, h = (max(w + 16, width("ref", theme.font_size, True) + 24), h + TAB + 10) if e.kind == "ref" \
                else (w + 16, h + 10)
            add(Row(e, e.kind, cols, y, h, e.label, frag, w, side))
        else:
            if "detail" in e.opts:
                raise MgramError(f"{e.kind} takes no detail=", e.line)
            w, h = label_size(e.label, theme, False)
            add(Row(e, e.kind, (0, len(lay.lanes) - 1), y, lh + (6 if e.kind == "divider" else 22), e.label,
                    frag, w))
        y += lay.rows[-1].h + GAP

    def targets(e):
        sides = [s for s in ("left", "right", "over") if s in e.opts]
        if (e.kind == "ref" and sides != ["over"]) or len(sides) != 1 or e.opts[sides[0]] is True:
            raise MgramError(f"expected '{e.kind} over=<id>[,<id>]'" + (
                "" if e.kind == "ref" else ", 'note left=<id>' or 'note right=<id>'"), e.line)
        cols = sorted(lane(i, e.line) for i in e.opts[sides[0]].split(","))
        if sides[0] != "over" and len(cols) > 1:
            raise MgramError(f"note {sides[0]}= takes one participant; over= takes several", e.line)
        return sides[0], (cols[0], cols[-1])

    def fragment(g, parent):
        nonlocal y
        f = Frag(g, y, [list(s) for s in stacks])
        if parent:
            parent.kids.append(f)
            parent.rows[-1] += 1
        y += TAB + 8
        block(g.id, f)
        if g.kind in SECTIONS:
            close_section(f, last=True)
        f.bottom = y
        y += GAP
        lay.frags.append(f)

    def block(pid, frag):
        for u in sorted(kids.get(pid, []), key=lambda u: u.line):
            if isinstance(u, Group):
                fragment(u, frag)
            elif isinstance(u, Connection):
                message(u, frag)
            else:
                element(u, frag)

    def unanswered(bar, end, branch=None):
        bar.y1 = max(bar.y1 or end, bar.y0 + 8)
        a, b = lay.id(bar.caller), lay.id(bar.lane)
        where = f" in its {branch} branch" if branch else ""
        lay.issues["no-reply"].append((bar.line, f"call {a} -> {b} (line {bar.line}) has no reply{where}",
                                       f"add 'reply {b} -> {a}'{where}" + (
                                           f": each branch of {branch} runs on its own, so a reply after the "
                                           "fragment answers no call" if branch else "")
                                       + ", or use send if the caller does not wait"))

    block(None, None)
    lay.end = y
    for s in stacks:
        for bar in s:
            unanswered(bar, y)


# ---------------------------------------------------------------- columns: from the content

def extents(lay, r):
    """(lane, offset) of the left and right end of what row r draws."""
    half, n = BAR / 2, len(lay.lanes)
    a, b = r.cols
    if r.kind in MESSAGES:
        if a == b:
            return (a, -half), (a, lay.edges(a, r.y)[1] + max(LOOP_W, 6 + r.w))
        i, j = sorted(r.cols)
        return (i, -max(half, lay.edges(i, r.y)[0])), (j, max(half, lay.edges(j, r.y)[1]))
    if r.side == "right":
        return (a, -half), (a, lay.edges(a, r.y)[1] + 8 + r.w)
    if r.side == "left":
        return (a, -lay.edges(a, r.y)[0] - 8 - r.w), (a, half)
    if r.kind in ("note", "ref"):
        o = r.w / 2 if a == b else 16
        return (a, -o), (b, o)
    return (0, -lay.lanes[0].w / 2), (n - 1, lay.lanes[-1].w / 2)


def guard(lines):
    return f"[{' '.join(lines)}]" if lines else ""


def header_width(f, theme):
    """Operator tab and guard, from the left border of the frame."""
    tab = width(f.group.kind, theme.font_size, True) + 18
    return tab + (8 + width(guard(f.group.label), theme.font_size) if f.group.label else 0) + 10


def columns(lay):
    """Lifeline positions: each gap as wide as the labels, notes and frames in it need."""
    theme, n = lay.theme, len(lay.lanes)
    need = [(i, i + 1, (lay.lanes[i].w + lay.lanes[i + 1].w) / 2 + 24) for i in range(n - 1)] + lay.need

    def clear(lo, hi, y):  # what reaches past its lane keeps MARGIN from the next lifeline
        if hi[0] < n - 1:
            need.append((hi[0], hi[0] + 1, hi[1] + MARGIN + lay.edges(hi[0] + 1, y)[0]))
        if lo[0] > 0:
            need.append((lo[0] - 1, lo[0], -lo[1] + MARGIN + lay.edges(lo[0] - 1, y)[1]))

    for r in lay.rows:
        r.lo, r.hi = extents(lay, r)
        a, b = r.cols
        if r.kind in MESSAGES and a != b:
            k = a if a < b else a - 1
            need.append((k, k + 1, max(r.w + 2 * MARGIN, MIN_ARROW) + lay.edges(k, r.y)[1]
                         + lay.edges(k + 1, r.y)[0]))
        elif r.kind in ("note", "ref") and a != b:
            need.append((a, b, r.w - 32))
        if r.kind not in ("divider", "delay"):
            clear(r.lo, r.hi, r.y)
    for f in lay.frags:
        inner = [(r.lo, r.hi) for r in lay.rows if r.frag is f] + [(k.lo, k.hi) for k in f.kids]
        lo = min((p[0] for p in inner), default=(0, -BAR / 2))
        hi = max((p[1] for p in inner), default=(n - 1, BAR / 2))
        f.lo, f.hi = (lo[0], lo[1] - PAD), (hi[0], hi[1] + PAD)
        clear(f.lo, f.hi, f.top)
        i = f.lo[0]
        if i < n - 1:  # guards stay in the first gap, clear of lifelines
            need.append((i, i + 1, header_width(f, theme) + f.lo[1] + MARGIN))
            need += [(i, i + 1, lay.edges(i, y)[1] + 6 + width(guard(g), theme.font_size) + MARGIN
                      + lay.edges(i + 1, y)[0]) for (y, _), g in zip(f.seps, f.guards[1:]) if g]
    gaps = [0.0] * (n - 1)
    for i, j, d in sorted(need, key=lambda c: c[1] - c[0]):
        short = d - sum(gaps[i:j])
        for k in range(i, j) if short > 0 else ():
            gaps[k] += short / (j - i)
    even = sorted(gaps)[len(gaps) // 2] if gaps else 0  # narrow gaps widen to the median: an even rhythm
    gaps = [max(g, even) for g in gaps]
    x = lay.lanes[0].w / 2
    for i, l in enumerate(lay.lanes):
        l.x = round(x)
        x += gaps[i] if i < n - 1 else 0


# ---------------------------------------------------------------- scene

def head(scene, lane, top, theme, labels):
    e, x, w, h = lane.el, lane.x, lane.w, lane.h
    cls = highlight("head", e.opts)
    box = (x - w / 2, top - h, x + w / 2, top)
    lw, lh = label_size(lane.label, theme, True)
    if e.kind in FIGURES:
        cy, fig = top - lh - 30, (x - 9, top - lh - 34, x + 9, top - lh - 4)
        scene.add(sc.Circle(x, cy + 4, 5, "actor"),
                  sc.Polyline([(x, cy + 9), (x, cy + 19)], "actor"), sc.Polyline([(x - 8, cy + 12), (x + 8, cy + 12)],
                                                                                 "actor"),
                  sc.Polyline([(x - 7, cy + 27), (x, cy + 19), (x + 7, cy + 27)], "actor"))
        labels.append(Label(lbox(x - lw / 2, top - lh, lw, lh), lane.label, "middle", "", True, e.id, e.line))
        box = fig
    elif e.kind == "store":
        x0, y0, x1, y1 = box
        r = 5
        scene.add(sc.Path(f"M{x0:g},{y0 + r:g} A{w / 2:g},{r} 0 0 1 {x1:g},{y0 + r:g} V{y1 - r:g} "
                          f"A{w / 2:g},{r} 0 0 1 {x0:g},{y1 - r:g} Z", cls),
                  sc.Path(f"M{x0:g},{y0 + r:g} A{w / 2:g},{r} 0 0 0 {x1:g},{y0 + r:g}", cls))
        labels.append(Label(lbox(x - lw / 2, (y0 + y1) / 2 + r - lh / 2, lw, lh), lane.label, "middle", "", True,
                            e.id, e.line, e.id))
    else:
        scene.add(sc.Rect(*box, cls))
        labels.append(Label(lbox(x - lw / 2, top - h / 2 - lh / 2, lw, lh), lane.label, "middle", "", True, e.id,
                            e.line, e.id))
    shape(scene, e, box)


def shape(scene, e, box):
    link = e.opts.get("detail")
    if link:
        scene.add(*detail_marker(box, line=e.line))
    scene.elements.append(sc.Shape(e.id, e.kind, box, e.line, link=link))


def message(scene, lay, r, labels):
    xs, (a, b), y = [l.x for l in lay.lanes], r.cols, r.y
    ck = lay.dtype.connections[r.kind]
    if a == b:
        x0, x1, xl = xs[a] + lay.edges(a, y)[1], xs[a] + lay.edges(a, y + LOOP_H)[1], xs[a] + lay.edges(a, y)[1]
        pts = [(x0, y), (x0 + LOOP_W, y), (x0 + LOOP_W, y + LOOP_H), (x1, y + LOOP_H)]
        box, anchor = lbox(xl + 6, y - 3 - r.h, r.w, r.h), "start"
    else:
        pts = [(xs[a] + (lay.edges(a, y)[1] if a < b else -lay.edges(a, y)[0]), y),
               (xs[b] + (-lay.edges(b, y)[0] if a < b else lay.edges(b, y)[1]), y)]
        box, anchor = free_place(lay, r, pts, labels), "middle"
    scene.add(sc.Polyline(pts, ck.style, r.src.line),
              arrow(pts[-2], pts[-1], ck.arrow_style, True) if r.kind in ("call", "msg") else open_arrow(pts[-2], pts[-1],
                                                                                                "head-open"))
    wire = sc.Wire(f"{r.kind} {r.src.a} -> {r.src.b}", r.kind, pts, r.src.line, (r.src.a.id, r.src.b.id), (0, 10))
    scene.lines.append(wire)
    if r.label:
        labels.append(Label(box, r.label, anchor, "", False, wire.name, r.src.line, ends=wire.ends))


def free_place(lay, r, pts, labels):
    """Box of the label of message r: at the middle of its arrow, else the free place nearest the middle,
    clear of activation bars and other labels; the gap next to the sender, which columns() widens for it,
    is the fallback."""
    (x0, y), (x1, _) = sorted(pts)
    xs = [l.x for l in lay.lanes]
    taken = [(xs[b.lane] + STEP * b.level - BAR / 2, b.y0, xs[b.lane] + STEP * b.level + BAR / 2, b.y1)
             for b in lay.bars] + [l.box for l in labels]
    for x in slide(x0 + MARGIN, x1 - MARGIN, r.w):
        box = lbox(x, y - 3 - r.h, r.w, r.h)
        if not any(rect_ov(inset(box, -4), t, 0) for t in taken):
            return box
    a, b = r.cols
    k = a if a < b else a - 1
    mid = (xs[k] + lay.edges(k, y)[1] + xs[k + 1] - lay.edges(k + 1, y)[0]) / 2
    return lbox(mid - r.w / 2, y - 3 - r.h, r.w, r.h)


def note(scene, lay, r, labels):
    xs, (a, b), theme = [l.x for l in lay.lanes], r.cols, lay.theme
    lw, lh = label_size(r.label, theme, False)
    if r.side == "right":
        x0 = xs[a] + lay.edges(a, r.y)[1] + 8
    elif r.side == "left":
        x0 = xs[a] - lay.edges(a, r.y)[0] - 8 - r.w
    else:
        x0 = (xs[a] + xs[b]) / 2 - max(r.w, xs[b] - xs[a] + 32) / 2
    x1, y0, y1 = (xs[a] + xs[b]) - x0 if r.side == "over" else x0 + r.w, r.y, r.y + r.h
    if r.kind == "ref":
        tw = width("ref", theme.font_size, True) + 18
        scene.add(sc.Rect(x0, y0, x1, y1, "ref"), tab(x0, y0, tw))
        labels.append(Label(lbox(x0 + 8, y0 + 3, tw - 16, theme.line_height), ["ref"], "start", "", True,
                            r.src.id, r.src.line, r.src.id))
        ly = y0 + TAB + (y1 - y0 - TAB - lh) / 2
    else:
        scene.add(sc.Path(f"M{x0:g},{y0:g} H{x1 - 8:g} L{x1:g},{y0 + 8:g} V{y1:g} H{x0:g} Z", "note"),
                  sc.Polyline([(x1 - 8, y0), (x1 - 8, y0 + 8), (x1, y0 + 8)], "note"))
        ly = y0 + 5
    labels.append(Label(lbox((x0 + x1) / 2 - lw / 2, ly, lw, lh), r.label, "middle", "", False, r.src.id,
                        r.src.line, r.src.id))
    shape(scene, r.src, (x0, y0, x1, y1))


def rule(scene, lay, r, labels):
    """divider: a labelled double line across all lifelines; delay: dotted lifelines and a label."""
    x0, x1 = lay.lanes[0].x - lay.lanes[0].w / 2, lay.lanes[-1].x + lay.lanes[-1].w / 2
    mid, cx = r.y + r.h / 2, (x0 + x1) / 2
    lw, lh = label_size(r.label, lay.theme, False)
    if r.kind == "divider":
        scene.add(sc.Polyline([(x0, mid - 1.5), (x1, mid - 1.5)], "divider"),
                  sc.Polyline([(x0, mid + 1.5), (x1, mid + 1.5)], "divider"))
        scene.extents.append((x0, mid - 2, x1, mid + 2))
        if r.label:
            scene.add(sc.Rect(cx - lw / 2 - 8, r.y, cx + lw / 2 + 8, r.y + r.h, "note"))
    if r.label:
        labels.append(Label(lbox(cx - lw / 2, mid - lh / 2, lw, lh), r.label, "middle",
                            "" if r.kind == "divider" else "muted", False, r.src.id, r.src.line,
                            halo=r.kind != "divider"))


def tab(x0, y0, w):
    return sc.Polygon([(x0, y0), (x0 + w, y0), (x0 + w, y0 + TAB - 6), (x0 + w - 6, y0 + TAB), (x0, y0 + TAB)],
                      "tab")


def frame(scene, lay, f, labels):
    theme, xs, g = lay.theme, [l.x for l in lay.lanes], f.group
    x0 = xs[f.lo[0]] + f.lo[1]
    x1 = max(xs[f.hi[0]] + f.hi[1], x0 + header_width(f, theme))
    f.box = (x0, f.top, x1, f.bottom)
    tw = width(g.kind, theme.font_size, True) + 18
    scene.add(sc.Rect(*f.box, "fragment", line=g.line), tab(x0, f.top, tw))
    labels.append(Label(lbox(x0 + 8, f.top + 3, tw - 16, theme.line_height), [g.kind], "start", "", True, g.id,
                        g.line, halo=False))
    for x, y, lines, line in [(x0 + tw + 8, f.top + 3, f.guards[0], g.line)] + [
            (xs[f.lo[0]] + lay.edges(f.lo[0], y)[1] + 6, y + 5, lines, e.line)
            for (y, e), lines in zip(f.seps, f.guards[1:])]:
        if lines:
            text = guard(lines)
            labels.append(Label(lbox(x, y, width(text, theme.font_size), theme.line_height), [text], "start",
                                "muted", False, g.id, line))
    for y, e in f.seps:
        scene.add(sc.Polyline([(x0, y), (x1, y)], "sep", e.line))
    scene.frames.append(sc.Frame(g.id, g.kind, f.box, g.line, list(g.members)))


def lifelines(scene, lay, top):
    delays = sorted((r.y, r.y + r.h) for r in lay.rows if r.kind == "delay")
    for l in lay.lanes:
        y = top
        for d0, d1 in delays:
            scene.add(sc.Polyline([(l.x, y), (l.x, d0)], "lifeline"), sc.Polyline([(l.x, d0), (l.x, d1)], "delay"))
            y = d1
        scene.add(sc.Polyline([(l.x, y), (l.x, lay.end)], "lifeline"))
        scene.extents.append((l.x, top, l.x, lay.end))


def build(model, dtype, theme, title="diagram", prepare=None, under=None):
    """prepare(lay) runs before the columns, under(scene, lay, labels) draws below the lifelines."""
    if model.texts:
        raise MgramError("a sequence diagram takes no 'text at'; write a note", model.texts[0].line)
    lay = Layout(model, dtype, theme, lanes(model, theme))
    walk(lay)
    if prepare:
        prepare(lay)
    columns(lay)
    scene, labels = sc.Scene(title, model.size, model.size_line), []
    top = max(l.h for l in lay.lanes)
    if under:
        under(scene, lay, labels)
    lifelines(scene, lay, top)
    for f in reversed(lay.frags):
        n = len(scene.items)
        frame(scene, lay, f, labels)
        claim(scene.items[n:], f.group.line)
    for b in sorted(lay.bars, key=lambda b: b.level):
        x = lay.lanes[b.lane].x + STEP * b.level
        scene.add(sc.Rect(x - BAR / 2, b.y0, x + BAR / 2, b.y1, "bar", line=b.line))
        scene.extents.append((x - BAR / 2, b.y0, x + BAR / 2, b.y1))
    for r in lay.rows:
        n = len(scene.items)
        {"note": note, "ref": note, "divider": rule, "delay": rule}.get(r.kind, message)(scene, lay, r, labels)
        claim(scene.items[n:], r.src.line)
    for lane in lay.lanes:
        n = len(scene.items)
        head(scene, lane, top, theme, labels)
        claim(scene.items[n:], lane.el.line)
    for l in labels:
        draw_label(scene, l, theme)
    lay.scene = scene
    return scene, lay


# ---------------------------------------------------------------- semantic checks

def check_unused(lay):
    used = {i for r in lay.rows if r.kind in MESSAGES for i in r.cols}
    for i, l in enumerate(lay.lanes):
        if i not in used:
            yield l.el.line, f"{l.el.kind} {l.el.id} has no message", f"add its messages or remove {l.el.id}"


def check_empty(lay):
    for f in lay.frags:
        lines = [f.group.line] + [e.line for _, e in f.seps]
        for n, line in zip(f.rows, lines):
            if not n:
                yield line, f"{f.group.kind} (line {f.group.line}) has an empty branch" if len(lines) > 1 else \
                    f"{f.group.kind} (line {line}) is empty", "add its messages or remove it"


def check_label(lay):
    for r in lay.rows:
        if r.kind in ("call", "send") and not r.src.label:
            yield r.src.line, f"{r.name} has no label", "name the call or message after ':'"


CHECKS = [
    Check("reply", "a reply that answers no open call from its receiver", lambda lay: lay.issues["reply"]),
    Check("no-reply", "a call without a reply; send is the message that expects none",
          lambda lay: lay.issues["no-reply"]),
    Check("empty", "a fragment or a branch without content", check_empty),
    Check("unused", "a participant without messages", check_unused),
    Check("message-label", "a call or send without a label", check_label),
]


def kind(name, doc, title, options=None, anonymous=False):
    return ElementKind(name, None, doc, title, options or {}, anonymous=anonymous)


NOTE_OPTIONS = {"over": "participant(s) it covers: over=a or over=a,c",
                "left": "the participant it stands left of", "right": "the participant it stands right of"}
ELEMENTS = [
    kind("participant", "A lifeline with a box: a component, task or device.", "participant", HIGHLIGHT),
    kind("actor", "A lifeline with a stick figure: a person.", "actor"),
    kind("store", "A lifeline with a cylinder: a database, flash or queue.", "store", HIGHLIGHT),
    kind("note", "A note in a row of its own; exactly one of over=, left=, right=.", "note", NOTE_OPTIONS,
         True),
    kind("ref", "A reference to another sequence, with detail=<file>: a frame over the participants.", "ref",
         {"over": NOTE_OPTIONS["over"]}, True),
    kind("divider", "A double line across all lifelines with an optional label: a new phase.", "divider",
         anonymous=True),
    kind("delay", "Dotted lifelines with an optional label: time passes.", "delay", anonymous=True),
    kind("else", "Inside alt: starts the next branch; the label is its guard.", "else", anonymous=True),
    kind("and", "Inside par: starts the next concurrent branch.", "and", anonymous=True),
]

CONNECTIONS = [
    ConnectionKind("call", "synchronous call, filled arrow head; activates the receiver until its reply"),
    ConnectionKind("send", "asynchronous message, open arrow head: an event, notification or interrupt"),
    ConnectionKind("reply", "return of a call, dashed with an open arrow head; ends the activation"),
]

GROUPS = [GroupKind(k, doc, anonymous=True) for k, doc in [
    ("alt", "alternatives: the first branch whose guard holds; further branches start with 'else : guard'"),
    ("opt", "optional: runs only if the guard holds"),
    ("loop", "repeats while the guard holds; the label says how often"),
    ("par", "concurrent branches, separated by 'and'"),
    ("break", "runs instead of the rest of the enclosing sequence, e.g. on an error"),
]]

STYLES = {
    **line_styles("call", "fg", 1.3), **line_styles("send", "fg", 1.3), **line_styles("reply", "fg", 1.3, "5 3"),
    "head": "fill:{surface};stroke:{fg};stroke-width:1.5",
    "actor": "fill:{bg};stroke:{fg};stroke-width:1.5;stroke-linecap:round",
    "lifeline": "fill:none;stroke:{line};stroke-width:1.2;stroke-dasharray:5 4",
    "delay": "fill:none;stroke:{muted};stroke-width:1.5;stroke-dasharray:1 4;stroke-linecap:round",
    "bar": "fill:{surface};stroke:{fg};stroke-width:1.2",
    "fragment": "fill:none;stroke:{muted};stroke-width:1.2",
    "tab": "fill:{surface};stroke:{muted};stroke-width:1.2",
    "sep": "fill:none;stroke:{muted};stroke-width:1.2;stroke-dasharray:5 4",
    "note": "fill:{surface};stroke:{muted};stroke-width:1.2",
    "ref": "fill:{bg};stroke:{muted};stroke-width:1.2",
    "divider": "fill:none;stroke:{muted};stroke-width:1",
}

SYNTAX = """\
participant|actor|store <id> [detail=<file>] [: label]
<message> <a> -> <b> [: label]           a -> a is a self-message
note over=<id>[,<id>]|left=<id>|right=<id> : text
ref over=<id>[,<id>] [detail=<file>] : name of the sequence
divider [: label]    delay [: label]
<fragment> [: guard] {     ... messages, notes, fragments ...     }
else [: guard]    and [: label]           next branch of alt, of par"""

EXAMPLE = """\
sequence numbered
size large
actor user : Technician
participant app : Phone app
participant node : Sensor node | BLE peripheral
store flash : Flash
send user -> app : start setup
call app -> node : connect
call node -> flash : read bond
reply flash -> node : keys
reply node -> app : connected
alt : bonded {
  call app -> node : read config
  reply node -> app : config
else : new device
  call app -> node : pair
  call node -> node : make keys
  reply node -> app : passkey
}
note over=app,node : link encrypted
loop : every 60 s {
  send node -> app : notify reading
}
delay : user closes the app
ref over=app,node : OTA update
"""

DOC = """\
UML sequence diagrams: participants side by side, messages top to bottom.
The order of the participants in the source is the order of the columns,
the order of the messages is the order of the rows; there is no `at` and no
placer. Column gaps follow from the labels, so labels are never scaled.

A call activates its receiver (a bar on the lifeline) until the receiver
replies to the caller; calls nest. Write each call with its reply, or use
send for a message that expects none. A self-call (`call a -> a`) draws a
short bar and needs no reply. Inside alt and par, each branch starts with
the activations open before the fragment, so each branch can carry its own
reply.

Size: a row of a one-line message takes about 28 px, a fragment adds about
50 px, a gap between two lifelines 100 to 200 px. Size small (360 x 300 px)
holds about 3 participants and 6 messages, medium (720 x 540 px) about 5
participants and 16 messages, large (1100 x 720 px) about 7 participants and
23 messages; each fragment costs about two messages. Split a longer
sequence at a phase and link the parts with
`ref over=a,b detail=<file> : name`."""

TYPE = DiagramType(
    "sequence", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, build=build, example=EXAMPLE, syntax=SYNTAX,
    flags={"numbered": "number the messages that have a label"}, styles=STYLES, element_options={},
    connection_options={})
