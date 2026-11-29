# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Label placement: element labels beside or inside their outline, line labels on or beside lines."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from .geometry import edges, ellipse_ov, head_boxes, inset, lbox, rect_ov, seg_hits, trim
from .registry import HEADS
from .text import width

SIDES = ("s", "n", "e", "w", "se", "ne", "sw", "nw")


@dataclass
class Label:
    box: tuple
    lines: list
    anchor: str
    cls: str
    bold_first: bool
    owner: str
    line: int
    inside: str | None = None
    on_line: bool = False
    ends: tuple = ()  # element ids at the ends of the labelled line
    halo: bool = True  # False: the text sits on a filled shape


@dataclass
class Block:
    """Lines of the content of an element, all in the style classes cls: b (bold), i (italic), small, muted."""
    lines: list
    cls: str = ""


def block_size(b, theme):
    small = "small" in b.cls.split()
    return (max((width(s, theme.small_size if small else theme.font_size, "b" in b.cls.split()) for s in b.lines),
                default=0), len(b.lines) * theme.line_height)


def label_size(lines, theme, bold_first):
    w = max((width(s, theme.font_size, True) if bold_first and i == 0
             else width(s, theme.small_size if bold_first else theme.font_size)
             for i, s in enumerate(lines)), default=0)
    return w, len(lines) * theme.line_height


class Obstacles:
    """Element outlines, lines, their heads and the labels placed so far; with frames, also the frame
    borders and frame labels, which keep a label min_space away."""

    def __init__(self, layout, frames=False):
        self.labels, self.space = layout.labels, layout.theme.min_space
        self.shapes = [(p.box, ellipse_ov if p.sym.round else rect_ov) for p in layout.elements.values()
                       if not p.kind.hub]
        self.segs = [(a, b, *bound(a, b)) for r in layout.connections for a, b in zip(r.pts, r.pts[1:])]
        self.heads = [b for r in layout.connections for b in head_boxes(r.pts, r.heads)]
        self.groups = set(layout.model.groups) if frames else set()
        self.borders = [(a, b, *bound(a, b)) for box, *_ in (layout.frames if frames else ()) for a, b in edges(box)]

    def hits(self, box, margin=0, own=(), on=False, shapes=None):
        """Obstacles within margin of box. own: segments of the label's line, which a label on it (on)
        ignores; a label beside it keeps min_space more from the other lines, so that it is not squeezed
        between two."""
        near, far = inset(box, -margin), inset(box, -self.space)
        apart = inset(box, -margin - self.space) if own and not on else near
        x0, y0, x1, y1 = inset(box, -margin - self.space)  # holds every test box; skip what lies outside
        shapes = self.shapes if shapes is None else shapes
        return (sum(ov(near, b, 1) for b, ov in shapes if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0)
                + sum(rect_ov(far if l.owner in self.groups else near, l.box, 1) for l in self.labels
                      if l.box[0] < x1 and l.box[2] > x0 and l.box[1] < y1 and l.box[3] > y0)
                + sum(seg_hits(a, b, near if (a, b) in own else apart) for a, b, *s in self.segs
                      if s[0] < x1 and s[2] > x0 and s[1] < y1 and s[3] > y0 and ((a, b) not in own or not on))
                + sum(rect_ov(box, b, 1) for b in self.heads if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0)
                + sum(seg_hits(a, b, far) for a, b, *s in self.borders
                      if s[0] < x1 and s[2] > x0 and s[1] < y1 and s[3] > y0))


def bound(a, b):
    return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])


def place_element_labels(layout):
    theme, obs = layout.theme, Obstacles(layout)
    for p in layout.elements.values():
        if p.sym.texts:
            layout.labels += [replace(t, box=(t.box[0] + p.x, t.box[1] + p.y, t.box[2] + p.x, t.box[3] + p.y))
                              for t in p.sym.texts]
            continue
        if not p.el.label:
            continue
        w, h = label_size(p.el.label, theme, True)
        x0, y0, x1, y1 = p.box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if p.kind.label_inside:
            layout.labels.append(Label(lbox(cx - w / 2, cy - h / 2, w, h), p.el.label, "middle", "", True, p.id,
                                       p.line, p.id))
            continue
        d = 5
        cand = {"s": ((cx - w / 2, y1 + d), "middle"), "n": ((cx - w / 2, y0 - d - h), "middle"),
                "e": ((x1 + d + 2, cy - h / 2), "start"), "w": ((x0 - d - 2 - w, cy - h / 2), "end"),
                "se": ((x1 + d, y1 + d), "start"), "ne": ((x1 + d, y0 - d - h), "start"),
                "sw": ((x0 - d - w, y1 + d), "end"), "nw": ((x0 - d - w, y0 - d - h), "end")}
        side = p.el.opts.get("label")
        order = [side] if side else list(p.kind.label_order or cand)
        others = [b for b in obs.shapes if b[0] != p.box]
        pick = min(order, key=lambda k: obs.hits(lbox(*cand[k][0], w, h), shapes=others))
        (lx, ly), anchor = cand[pick]
        layout.labels.append(Label(lbox(lx, ly, w, h), p.el.label, anchor, "", True, p.id, p.line))


def place_end_labels(layout):
    """The texts from= and to= of a line beside its start and end, past a head, on the freer side."""
    theme, obs = layout.theme, Obstacles(layout)
    for r in layout.connections:
        for opt, pq, shape in (("from", r.pts[:2], r.tail), ("to", r.pts[:-3:-1], r.head)):
            if opt not in r.conn.opts:
                continue
            p, q = pq
            lines = [str(r.conn.opts[opt])]
            w, h = label_size(lines, theme, False)
            d = (HEADS[shape][0] if shape else 0) + 4
            ux, uy = (q[0] > p[0]) - (q[0] < p[0]), (q[1] > p[1]) - (q[1] < p[1])
            if uy == 0:  # horizontal: above or below, starting past the head
                x = p[0] + d if ux > 0 else p[0] - d - w
                cand = [(x, p[1] - 3 - h), (x, p[1] + 3)]
            else:
                y = p[1] + d if uy > 0 else p[1] - d - h
                cand = [(p[0] + 5, y), (p[0] - 5 - w, y)]
            x, y = min(cand, key=lambda c: obs.hits(lbox(c[0], c[1], w, h), 2))
            layout.labels.append(Label(lbox(x, y, w, h), lines, "start", "muted", False, r.name, r.line,
                                       ends=(r.a.el.id, r.b.el.id)))


def slide(a, b, w):
    """Start positions of a label of length w within a to b in steps of 5, the middle first."""
    mid, n = (a + b - w) / 2, int((b - a - w) / 5)
    return [mid + k // 2 * 5 * (1 if k % 2 else -1) for k in range(1, max(n, 0) + 2)]


def candidates(r, w, h):
    """(x, y, penalty, on the line, segment) for the label of r. A label on the line keeps clear of
    bends and arrow heads; a label beside it is the fallback."""
    on, out = r.ck.label_on_line, []
    room = [max(0, HEADS[h][0] - 10) if h else 0 for h in (r.tail, r.head)]  # 10 px are kept anyway
    pts = trim(r.pts, *room)
    for s in sorted(zip(pts, pts[1:]), key=lambda s: (-math.dist(*s), s)):
        (x0, y0), (x1, y1) = sorted(s)
        if abs(y0 - y1) < 0.5:
            if on:
                out += [(x, y0 - h / 2, 0.5 * (x1 - x0 < w + 20), True, s) for x in slide(x0 + 10, x1 - 10, w)]
            for x in slide(x0 + 6, x1 - 6, w):
                out += [(x, y0 - 5 - h, 0.25 * on, False, s), (x, y0 + 5, 0.25 * on, False, s)]
        else:
            if on:
                out += [(x0 - w / 2, y, 0.5 * (y1 - y0 < h + 20), True, s) for y in slide(y0 + 10, y1 - 10, h)]
            for y in slide(y0 + 6, y1 - 6, h):
                out += [(x0 + 6, y, 0.25 * on, False, s), (x0 - 6 - w, y, 0.25 * on, False, s)]
    return out


def inner(r):
    """The line joins two members of one group, whose frame then encloses its label."""
    return r.a.el.el.group is not None and r.a.el.el.group == r.b.el.el.group


def wrap(lines):
    """A one-line label split into two at the space nearest its middle, else None."""
    s = lines[0] if len(lines) == 1 else ""
    spaces = [k for k, ch in enumerate(s) if ch == " "]
    if not spaces:
        return None
    k = min(spaces, key=lambda k: abs(k - len(s) / 2))
    return [s[:k], s[k + 1:]]


def place_line_labels(layout, inside):
    """Labels of the lines inside a group (inside=True), which come before the frames, or of all
    others and text labels, which keep clear of the frames. A label beside a line keeps clear of other
    lines, so that it is not squeezed between two. A label without a free place is tried in two lines."""
    theme, obs = layout.theme, Obstacles(layout, frames=not inside)
    for r in layout.connections:
        label = r.text(r.pts[:2])
        if not label or inner(r) != inside:
            continue
        own, best = set(zip(r.pts, r.pts[1:])), None
        for lines, cost in ((label, 0), (None if r.parts else wrap(label), 0.6)):
            if lines is None or best and best[0] == 0:
                continue
            w, h = label_size(lines, theme, False)
            for x, y, penalty, at, seg in candidates(r, w, h):
                box = lbox(x, y, w, h)
                score = cost + penalty + 2 * obs.hits(box, 2 if at else 3, own, at)
                if best is None or score < best[0]:
                    best = (score, box, r.text(seg) if r.parts else lines, at)
        _, box, lines, at = best
        layout.labels.append(Label(box, lines, "middle" if at else "start", "muted", False, r.name, r.line,
                                   on_line=at, ends=(r.a.el.id, r.b.el.id)))
    if inside:
        return
    g = theme.grid
    for t in layout.model.texts:
        w, h = label_size(t.label, theme, False)
        layout.labels.append(Label(lbox(t.at[0] * g, t.at[1] * g - h / 2, w, h), t.label, "start", "muted", False,
                                   "text", t.line))
