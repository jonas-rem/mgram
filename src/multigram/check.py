"""Findings and the geometric checks, which see only the scene."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from .geometry import crossing, gap, inset, overlap, parallel_gap, rect_ov, seg_hits

CHECKS = {
    "overlap": "two element outlines overlap",
    "through": "a line runs through an element",
    "on-top": "two lines run on top of each other",
    "label-overlap": "a label overlaps another label, an element or a line",
    "label-fit": "a label does not fit inside its element",
    "spacing": "elements or parallel lines closer than the minimum spacing",
    "crossings": "more line crossings than the limit of the theme",
    "size": "the diagram is larger than its size setting",
}


@dataclass
class Finding:
    check: str
    line: int
    message: str
    fix: str = ""

    def __str__(self):
        return f"line {self.line}: {self.message}" + (f"; fix: {self.fix}" if self.fix else "") + f" [{self.check}]"

    def to_dict(self):
        return asdict(self)


def check_names(dtype):
    return {**CHECKS, **{c.name: c.doc for c in dtype.checks}}


def run(scene, layout, dtype, theme, allows=None):
    found = geometric(scene, theme)
    for c in dtype.checks:
        found += [Finding(c.name, *item) for item in c.fn(layout)]
    out, seen = [], set()
    for f in found:
        key = (f.check, f.message)
        if key not in seen and f.check not in (allows or {}):
            seen.add(key)
            out.append(f)
    return sorted(out, key=lambda f: f.line)


def geometric(scene, theme):
    g = theme.grid
    out = []

    def u(x, y):
        return f"{x / g:.1f}".rstrip("0").rstrip(".") + "," + f"{y / g:.1f}".rstrip("0").rstrip(".")

    def units(px):
        return f"{math.ceil(px / g * 2) / 2:g}"

    def push(a, b, need):
        """Fix text: move outline b away from a until `need` px are free."""
        ox = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0]) + need
        oy = min(a.box[3], b.box[3]) - max(a.box[1], b.box[1]) + need
        ca, cb = ((a.box[0] + a.box[2]) / 2, (a.box[1] + a.box[3]) / 2), ((b.box[0] + b.box[2]) / 2,
                                                                            (b.box[1] + b.box[3]) / 2)
        if ox <= oy:
            return f"move {b.id} {units(ox)} units {'right' if cb[0] >= ca[0] else 'left'}"
        return f"move {b.id} {units(oy)} units {'down' if cb[1] >= ca[1] else 'up'}"

    def where(s):
        return f"{s.kind} {s.id} ({u(*s.box[:2])} to {u(*s.box[2:])})"

    shapes = [s for s in scene.elements if not s.point]
    ids = {s.id for s in scene.elements}
    segs = [(w, a, b) for w in scene.lines for a, b in w.segments()]

    for i, a in enumerate(shapes):
        for b in shapes[i + 1:]:
            first, second = (a, b) if a.line <= b.line else (b, a)
            if rect_ov(a.box, b.box, 1):
                out.append(Finding("overlap", second.line, f"{where(second)} overlaps {where(first)}",
                                   push(first, second, theme.min_space)))
            elif 0.5 < gap(a.box, b.box) < theme.min_space:
                out.append(Finding("spacing", second.line, f"{where(second)} is {gap(a.box, b.box):.0f} px from "
                                   f"{where(first)}, less than {theme.min_space:g} px",
                                   push(first, second, theme.min_space)))
    for w, a, b in segs:
        for s in shapes:
            if seg_hits(a, b, inset(s.box, 1.5)):
                out.append(Finding("through", w.line, f"{w.name} runs through {s.kind} {s.id} near {u(*a)} -> "
                                   f"{u(*b)}", f"add a via point that leads around {s.id}, or move {s.id}"))
    crossings = []
    for i, (w, a, b) in enumerate(segs):
        for v, c, d in segs[i + 1:]:
            if v is w:
                continue
            if overlap(a, b, c, d):
                out.append(Finding("on-top", v.line, f"{w.name} and {v.name} run on top of each other near "
                                   f"{u(*a)}", f"give one of them a via point at least "
                                   f"{units(theme.min_space)} units away"))
                continue
            d_par = parallel_gap(a, b, c, d)
            if d_par is not None and 1 <= d_par < theme.min_space:
                out.append(Finding("spacing", v.line, f"{w.name} and {v.name} run {d_par:.0f} px apart near "
                                   f"{u(*c)}, less than {theme.min_space:g} px",
                                   f"move a via point of one of them by {units(theme.min_space)} units"))
            x = crossing(a, b, c, d)
            if x:
                crossings.append((x, v))
    if len(crossings) > theme.crossing_limit:
        pts = ", ".join(u(*x) for x, _ in crossings[:5])
        out.append(Finding("crossings", crossings[0][1].line,
                           f"{len(crossings)} line crossings, more than {theme.crossing_limit} (at {pts}, ...)",
                           "move elements so that connected ones are neighbours, split the diagram, "
                           "or write 'allow crossings : <reason>'"))

    for i, l in enumerate(scene.labels):
        name = f"label '{l.lines[0]}'"
        for m in scene.labels[i + 1:]:
            if rect_ov(l.box, m.box, 1):
                out.append(Finding("label-overlap", max(l.line, m.line), f"{name} overlaps label '{m.lines[0]}'",
                                   label_fix(l, ids)))
        for s in shapes:
            if s.id != l.inside and rect_ov(l.box, s.box, 1):
                out.append(Finding("label-overlap", l.line, f"{name} overlaps {s.id}", label_fix(l, ids)))
        for w, a, b in segs:
            if seg_hits(a, b, inset(l.box, 1)):
                out.append(Finding("label-overlap", l.line, f"{name} is crossed by {w.name}", label_fix(l, ids)))
        if l.inside:
            s = next(s for s in scene.elements if s.id == l.inside)
            if not contains(inset(s.box, 2), l.box):
                out.append(Finding("label-fit", l.line, f"{name} does not fit inside {s.kind} {s.id}",
                                   f"shorten the label or enlarge {s.id}"))

    x0, y0, x1, y1 = scene.bounds()
    w, h = x1 - x0 + 2 * theme.pad, y1 - y0 + 2 * theme.pad
    mw, mh = theme.sizes[scene.size]
    if w > mw + 0.5 or h > mh + 0.5:
        bigger = [k for k, (a, b) in theme.sizes.items() if a >= w and b >= h and (a, b) > (mw, mh)]
        fix = f"write 'size {bigger[0]}', or " if bigger else ""
        out.append(Finding("size", scene.size_line, f"diagram is {w:.0f} x {h:.0f} px, larger than size "
                           f"{scene.size} ({mw} x {mh} px)", fix + "split it into an overview and detail diagrams"))
    return out


def contains(outer, inner):
    return (outer[0] <= inner[0] + 0.01 and outer[1] <= inner[1] + 0.01
            and inner[2] <= outer[2] + 0.01 and inner[3] <= outer[3] + 0.01)


def label_fix(l, ids):
    if l.owner in ids:
        return f"set label=<side> on {l.owner}, move {l.owner} or shorten the label"
    return "move the line or text, or shorten the label"
