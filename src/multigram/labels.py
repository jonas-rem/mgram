"""Label placement: element labels beside or inside their outline, line labels on or beside lines."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .geometry import ellipse_ov, inset, lbox, rect_ov, seg_hits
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


def label_size(lines, theme, bold_first):
    w = max((width(s, theme.font_size, True) if bold_first and i == 0
             else width(s, theme.small_size if bold_first else theme.font_size)
             for i, s in enumerate(lines)), default=0)
    return w, len(lines) * theme.line_height


class Obstacles:
    """Element outlines, lines and labels placed so far; frame borders count as lines."""

    def __init__(self, layout, frames=False):
        self.labels = layout.labels
        self.shapes = [(p.box, ellipse_ov if p.sym.round else rect_ov) for p in layout.elements.values()
                       if not p.kind.hub]
        self.segs = [(a, b) for r in layout.connections for a, b in zip(r.pts, r.pts[1:])]
        for (x0, y0, x1, y1), *_ in layout.frames if frames else ():
            self.segs += [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1))]

    def hits(self, box, margin=0, skip=(), shapes=None):
        return (sum(ov(box, b, 1) for b, ov in (self.shapes if shapes is None else shapes))
                + sum(rect_ov(box, l.box, 1) for l in self.labels)
                + sum(seg_hits(a, b, inset(box, -margin)) for a, b in self.segs if (a, b) not in skip))


def place_element_labels(layout):
    theme, obs = layout.theme, Obstacles(layout)
    for p in layout.elements.values():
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


def slide(a, b, w):
    """Start positions of a label of length w within a to b in steps of 5, the middle first."""
    mid, n = (a + b - w) / 2, int((b - a - w) / 5)
    return [mid + k // 2 * 5 * (1 if k % 2 else -1) for k in range(1, max(n, 0) + 2)]


def candidates(r, w, h):
    """(x, y, penalty, on the line) for the label of r. A label on the line keeps clear of bends and
    arrow heads; a label beside it is the fallback."""
    on, out = r.ck.label_on_line, []
    for a, b in sorted(zip(r.pts, r.pts[1:]), key=lambda s: (-math.dist(*s), s)):
        (x0, y0), (x1, y1) = sorted((a, b))
        if abs(y0 - y1) < 0.5:
            if on:
                out += [(x, y0 - h / 2, 0.5 * (x1 - x0 < w + 20), True) for x in slide(x0 + 10, x1 - 10, w)]
            for x in slide(x0 + 6, x1 - 6, w):
                out += [(x, y0 - 5 - h, 0.25 * on, False), (x, y0 + 5, 0.25 * on, False)]
        else:
            if on:
                out += [(x0 - w / 2, y, 0.5 * (y1 - y0 < h + 20), True) for y in slide(y0 + 10, y1 - 10, h)]
            for y in slide(y0 + 6, y1 - 6, h):
                out += [(x0 + 6, y, 0.25 * on, False), (x0 - 6 - w, y, 0.25 * on, False)]
    return out


def inner(r):
    """The line joins two members of one group, whose frame then encloses its label."""
    return r.a.el.el.group is not None and r.a.el.el.group == r.b.el.el.group


def place_line_labels(layout, inside):
    """Labels of the lines inside a group (inside=True), which come before the frames, or of all
    others and text labels, which keep clear of the frames. A label beside a line keeps clear of other
    lines, so that it is not squeezed between two."""
    theme, obs = layout.theme, Obstacles(layout, frames=not inside)
    for r in layout.connections:
        if not r.conn.label or inner(r) != inside:
            continue
        w, h = label_size(r.conn.label, theme, False)
        own = set(zip(r.pts, r.pts[1:]))
        x, y, _, at = min(candidates(r, w, h),
                          key=lambda c: c[2] + obs.hits(lbox(c[0], c[1], w, h), 2 if c[3] else 3, own if c[3] else ()))
        layout.labels.append(Label(lbox(x, y, w, h), r.conn.label, "middle" if at else "start", "muted", False,
                                   r.name, r.line, on_line=at, ends=(r.a.el.id, r.b.el.id)))
    if inside:
        return
    g = theme.grid
    for t in layout.model.texts:
        w, h = label_size(t.label, theme, False)
        layout.labels.append(Label(lbox(t.at[0] * g, t.at[1] * g - h / 2, w, h), t.label, "start", "muted", False,
                                   "text", t.line))
