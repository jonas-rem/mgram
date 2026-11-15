"""Findings and the geometric checks, which see only the scene."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path

from .geometry import (crossing, ellipse_ov, gap, head_boxes, horizontal, inset, num, overlap, parallel_gap, rect_ov,
                       seg_hits, seg_hits_ellipse, shared)
from .place import downward

CHECKS = {
    "overlap": "two element outlines overlap",
    "through": "a line runs through an element",
    "on-top": "two lines run on top of each other",
    "label-overlap": "a label overlaps another label, an element or a line",
    "label-fit": "a label does not fit inside its element",
    "label-between": "a label beside a line that lies as close to another parallel line",
    "spacing": "elements or parallel lines closer than the minimum spacing",
    "crossings": "more line crossings than the limit of the theme",
    "size": "the diagram is larger than its size setting",
    "frame": "an element or frame inside a group frame it does not belong to, or two frames that overlap",
    "border": "a line that runs along a frame border, or a label that crosses one",
    "detail": "a detail= file that does not exist",
}
SIDE_NAMES = {"n": "north", "e": "east", "s": "south", "w": "west"}
TOLERANCE = 1.03  # a diagram may exceed its size setting by 3 %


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


def run(scene, layout, dtype, theme, allows=None, base=None):
    """base: directory that detail= files are relative to (default: the current directory)."""
    model = getattr(layout, "model", None)
    turn = None
    if dtype.placer is not None and model is not None and not downward(model, dtype):
        turn = "remove the flag horizontal" if dtype.down else "try the flag vertical"
    found = (geometric(scene, theme) + size(scene, theme, turn) + frames(scene, theme)
             + details(scene, Path(base or ".")))
    for c in dtype.checks:
        found += [Finding(c.name, *item) for item in c.fn(layout)]
    out, seen = [], set()
    for f in found:
        key = (f.check, f.message)
        if key not in seen and f.check not in (allows or {}):
            seen.add(key)
            out.append(f)
    return sorted(out, key=lambda f: f.line)


class Units:
    """Positions and distances of the scene in grid units, for messages."""

    def __init__(self, theme):
        self.g = theme.grid

    def pt(self, x, y):
        return f"{num(x / self.g)},{num(y / self.g)}"

    def len(self, px):
        return f"{math.ceil(px / self.g * 2) / 2:g}"


def geometric(scene, theme):
    u, space, out = Units(theme), theme.min_space, []

    def push(a, b, need):
        """Fix text: move outline b away from a until `need` px are free."""
        ox = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0]) + need
        oy = min(a.box[3], b.box[3]) - max(a.box[1], b.box[1]) + need
        ca, cb = ((a.box[0] + a.box[2]) / 2, (a.box[1] + a.box[3]) / 2), ((b.box[0] + b.box[2]) / 2,
                                                                            (b.box[1] + b.box[3]) / 2)
        if ox <= oy:
            return f"move {b.id} {u.len(ox)} units {'right' if cb[0] >= ca[0] else 'left'}"
        return f"move {b.id} {u.len(oy)} units {'down' if cb[1] >= ca[1] else 'up'}"

    def where(s):
        return f"{s.kind} {s.id} ({u.pt(*s.box[:2])} to {u.pt(*s.box[2:])})"

    shapes = [s for s in scene.elements if not s.point]
    segs = [(w, a, b) for w in scene.lines for a, b in w.segments()]

    for i, a in enumerate(shapes):
        for b in shapes[i + 1:]:
            first, second = (a, b) if a.line <= b.line else (b, a)
            if rect_ov(a.box, b.box, 1):
                out.append(Finding("overlap", second.line, f"{where(second)} overlaps {where(first)}",
                                   push(first, second, space)))
            elif 0.5 < gap(a.box, b.box) < space:
                out.append(Finding("spacing", second.line, f"{where(second)} is {gap(a.box, b.box):.0f} px from "
                                   f"{where(first)}, less than {space:g} px", push(first, second, space)))
    for w, a, b in segs:
        for s in shapes:
            if (seg_hits_ellipse if s.round else seg_hits)(a, b, inset(s.box, 1.5)):
                out.append(Finding("through", w.line, f"{w.name} runs through {s.kind} {s.id} near {u.pt(*a)} -> "
                                   f"{u.pt(*b)}", f"add a via point that leads around {s.id}, or move {s.id}"))
    crossings = []
    for i, (w, a, b) in enumerate(segs):
        for v, c, d in segs[i + 1:]:
            if v is w:
                continue
            if overlap(a, b, c, d):
                out.append(Finding("on-top", v.line, f"{w.name} and {v.name} run on top of each other near "
                                   f"{u.pt(*a)}", f"give one of them a via point at least {u.len(space)} units away"))
                continue
            d_par = parallel_gap(a, b, c, d, theme.grid / 2)
            if d_par is not None and 1 <= d_par < space:
                out.append(Finding("spacing", v.line, f"{w.name} and {v.name} run {d_par:.0f} px apart near "
                                   f"{u.pt(*c)}, less than {space:g} px",
                                   f"move a via point of one of them by {u.len(space)} units"))
            x = crossing(a, b, c, d)
            if x:
                crossings.append((x, v))
    if len(crossings) > theme.crossing_limit:
        pts = ", ".join(u.pt(*x) for x, _ in crossings[:5])
        out.append(Finding("crossings", crossings[0][1].line,
                           f"{len(crossings)} line crossings, more than {theme.crossing_limit} (at {pts}, ...)",
                           "move elements so that connected ones are neighbours, split the diagram, "
                           "or write 'allow crossings : <reason>'"))
    return out + labels(scene, theme, shapes, segs)


def labels(scene, theme, shapes, segs):
    out, wires = [], {w.name: w for w in scene.lines}
    for i, l in enumerate(scene.labels):
        name = f"label '{l.lines[0]}'"
        for m in scene.labels[i + 1:]:
            if rect_ov(l.box, m.box, 1):
                out.append(Finding("label-overlap", max(l.line, m.line), f"{name} overlaps label '{m.lines[0]}'",
                                   label_fix(scene, l, m)))
        for s in shapes:
            if s.id != l.inside and (ellipse_ov if s.round else rect_ov)(l.box, s.box, 1):
                out.append(Finding("label-overlap", l.line, f"{name} overlaps {s.id}", label_fix(scene, l)))
        for w, a, b in segs:
            if seg_hits(a, b, inset(l.box, 1)) and not (l.on_line and w.name == l.owner):
                out.append(Finding("label-overlap", l.line, f"{name} is crossed by {w.name}",
                                   label_fix(scene, l, wires.get(w.name))))
        for w in scene.lines:
            if any(rect_ov(l.box, b, 1) for b in head_boxes(w.pts, w.heads)):
                out.append(Finding("label-overlap", l.line, f"{name} covers an arrow head of {w.name}",
                                   label_fix(scene, l, w)))
        if l.inside:
            s = next(s for s in scene.elements if s.id == l.inside)
            if not (in_ellipse if s.round else contains)(inset(s.box, 2), l.box):
                out.append(Finding("label-fit", l.line, f"{name} does not fit inside {s.kind} {s.id}",
                                   f"shorten the label or enlarge {s.id}"))
        own = wires.get(l.owner)
        if own and not l.on_line:
            other = between(l.box, own, scene.lines, theme.grid)
            if other:
                out.append(Finding("label-between", l.line, f"{name} of {own.name} lies as close to {other.name}",
                                   label_fix(scene, l, other)))
    return out


def side_of(box, pt):
    x, y = pt
    d = {"w": abs(x - box[0]), "e": abs(x - box[2]), "n": abs(y - box[1]), "s": abs(y - box[3])}
    return min(d, key=d.get)


def crowded(scene, wires):
    """(count, element id, side) of the side with most line ends among the ends of the given lines."""
    shapes = {s.id: s for s in scene.elements if not s.point}
    count = {}
    for w in scene.lines:
        for el, pt in zip(w.ends, (w.pts[0], w.pts[-1])):
            if el in shapes:
                key = (el, side_of(shapes[el].box, pt))
                count[key] = count.get(key, 0) + 1
    keys = {(el, side_of(shapes[el].box, pt)) for w in wires for el, pt in zip(w.ends, (w.pts[0], w.pts[-1]))
            if el in shapes}
    return max(((count[k], *k) for k in keys), default=None)


def label_fix(scene, l, other=None):
    """Fix text for a crowded label: names the crowded side or what to move apart."""
    if l.inside:
        return f"shorten the label or enlarge {l.owner}"
    wires = [w for w in scene.lines if w.name == l.owner]
    if not wires:
        if l.owner in {s.id for s in scene.elements}:
            return f"set label=<side> on {l.owner}, move {l.owner} or shorten the label"
        return "move the line or text, or shorten the label"
    if other is not None and hasattr(other, "ends"):
        wires.append(other)
    elif other is not None:
        wires += [w for w in scene.lines if w.name == other.owner]
    busy = crowded(scene, wires)
    if busy and busy[0] >= 3:
        n, el, side = busy
        turn = "n" if side in "ew" else "e"
        return (f"{n} lines on the {SIDE_NAMES[side]} side of {el}; make {el} "
                f"{'taller' if side in 'ew' else 'wider'} or attach one of them to another side ({el}.{turn})")
    ends = sorted({e for w in wires for e in w.ends})
    return f"shorten the label, or give its line more room: move {' or '.join(ends)}"


def between(box, own, lines, grid):
    """Another line that runs parallel beside the label `box` as close as its own line `own`."""
    def dist(a, b):
        h = horizontal(a, b)
        lo, hi = (box[0], box[2]) if h else (box[1], box[3])
        if shared(a, b, (lo, lo), (hi, hi), 0 if h else 1) <= 0:
            return None
        c, (b0, b1) = (a[1], (box[1], box[3])) if h else (a[0], (box[0], box[2]))
        return h, (-1 if c <= b0 else 1 if c >= b1 else 0), max(b0 - c, c - b1, 0)

    near = [d for a, b in own.segments() if (d := dist(a, b)) and d[1]]
    if not near:
        return None
    h, side, d0 = min(near, key=lambda d: d[2])
    for w in lines:
        if w is own:
            continue
        for a, b in w.segments():
            d = dist(a, b)
            if d and d[0] == h and d[1] == -side and d[2] <= max(d0 + 4, 0) and d[2] < grid:
                return w
    return None


def size(scene, theme, turn=None):
    """A diagram larger than its size setting. When it is only slightly larger, shorter labels or `turn`,
    the fix that lays a left-to-right diagram out from top to bottom, come first in the fix."""
    x0, y0, x1, y1 = scene.bounds()
    w, h = x1 - x0 + 2 * theme.pad, y1 - y0 + 2 * theme.pad
    mw, mh = theme.sizes[scene.size]
    if w <= mw * TOLERANCE and h <= mh * TOLERANCE:
        return []
    fixes = []
    if max(w / mw, h / mh) <= 1.15 and w / mw >= h / mh:
        lines = {w.name for w in scene.lines}
        longest = sorted((l for l in scene.labels if l.owner in lines), key=lambda l: l.box[0] - l.box[2])[:3]
        fixes.append("shorten the longest labels (" + ", ".join(f"'{' '.join(l.lines)}'" for l in longest) + ")")
        if turn and w / mw > h / mh:
            fixes.append(turn)
    bigger = sorted((k for k, (a, b) in theme.sizes.items() if a >= w and b >= h and k != scene.size),
                    key=lambda k: theme.sizes[k][0] * theme.sizes[k][1])
    fixes += [f"write 'size {bigger[0]}'"] if bigger else []
    fixes.append("split it into an overview and detail diagrams")
    return [Finding("size", scene.size_line, f"diagram is {w:.0f} x {h:.0f} px, larger than size {scene.size} "
                    f"({mw} x {mh} px)", ", or ".join(fixes))]


def edges(box):
    x0, y0, x1, y1 = box
    return [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1))]


def frames(scene, theme):
    out, inside = [], {f.id: set(f.members) for f in scene.frames}
    for f in scene.frames:  # members of nested groups belong to the outer frame too
        stack = list(inside[f.id])
        while stack:
            m = stack.pop()
            new = inside.get(m, set()) - inside[f.id]
            inside[f.id] |= new
            stack += new
    u = Units(theme)
    for f in scene.frames:
        for s in scene.elements:
            if s.id not in inside[f.id] and rect_ov(f.box, s.box, 1):
                out.append(Finding("frame", s.line, f"{s.kind} {s.id} lies inside the frame of {f.kind} {f.id}, "
                                   f"which it does not belong to", f"move {s.id} out of the frame, or into "
                                   f"the group in the source"))
        for o in scene.frames:
            if o is f or o.id in inside[f.id] or f.id in inside[o.id] or not rect_ov(f.box, o.box, 1):
                continue
            if contains(f.box, o.box):
                out.append(Finding("frame", o.line, f"frame of {o.kind} {o.id} lies inside {f.kind} {f.id}, "
                                   f"which it does not belong to", f"move the members of {o.id} out of {f.id}"))
            elif o.line > f.line and not contains(o.box, f.box):
                out.append(Finding("frame", o.line, f"frames of {f.kind} {f.id} and {o.kind} {o.id} overlap",
                                   "move the members of one of them apart"))
        for w in scene.lines:
            for a, b in w.segments():
                if any((d := parallel_gap(a, b, c, e, theme.grid)) is not None and d < theme.min_space
                       for c, e in edges(f.box)):
                    out.append(Finding("border", w.line, f"{w.name} runs along the border of {f.kind} {f.id} "
                                       f"near {u.pt(*a)}", f"move {' or '.join(w.ends)} so that the line keeps "
                                       f"{u.len(theme.min_space)} units from the border"))
                    break
        for l in scene.labels:
            if l.owner != f.id and any(seg_hits(a, b, inset(l.box, 1)) for a, b in edges(f.box)):
                out.append(Finding("border", l.line, f"label '{l.lines[0]}' crosses the border of {f.kind} "
                                   f"{f.id}", "shorten the label, or move its line or element away from the border"))
    return out


def details(scene, base):
    return [Finding("detail", s.line, f"detail diagram '{s.link}' of {s.id} does not exist (in {base})",
                    "fix the path; it is relative to this file")
            for s in scene.elements if s.link and not (base / s.link).is_file()]


def in_ellipse(outer, inner):
    a, b = (outer[2] - outer[0]) / 2, (outer[3] - outer[1]) / 2
    if a <= 0 or b <= 0:
        return False
    cx, cy = outer[0] + a, outer[1] + b
    return all(((x - cx) / a) ** 2 + ((y - cy) / b) ** 2 <= 1.0001 for x in inner[::2] for y in inner[1::2])


def contains(outer, inner):
    return (outer[0] <= inner[0] + 0.01 and outer[1] <= inner[1] + 0.01
            and inner[2] <= outer[2] + 0.01 and inner[3] <= outer[3] + 0.01)
