# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Default build, the grid pipeline: positions, symbols with ports, routing, labels, group frames, legend."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from . import scene as sc
from .dsl import MgramError
from .geometry import inset, lbox, num, rect_ov, rounded, trim, union
from .labels import (SIDES as LABEL_SIDES, Label, block_size, label_size, place_element_labels, place_end_labels,
                     place_line_labels)
from .place import MARKS, SPACE, Placement, chain, downward, parent, rows, shared_lines
from .registry import BALL, HEADS, Symbol, highlight
from .route import SIDES, attach, route_all
from .text import width


@dataclass
class Placed:
    el: object  # dsl.Element
    kind: object  # registry.ElementKind
    sym: object  # registry.Symbol
    x: float
    y: float
    rot: int = 0
    mirror: bool = False

    @property
    def id(self):
        return self.el.id

    @property
    def line(self):
        return self.el.line

    def tf(self, x, y, vec=False):
        if self.mirror:
            x = -x
        c, s = round(math.cos(math.radians(self.rot))), round(math.sin(math.radians(self.rot)))
        x, y = x * c - y * s, x * s + y * c
        return (x, y) if vec else (self.x + x, self.y + y)

    def port(self, name):
        p = self.sym.ports[name]
        (x, y), (nx, ny) = self.tf(p.x, p.y), self.tf(p.nx, p.ny, True)
        return x, y, nx, ny

    @property
    def box(self):
        x0, y0, x1, y1 = self.sym.box
        (ax, ay), (bx, by) = self.tf(x0, y0), self.tf(x1, y1)
        return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


@dataclass
class FrameEnd:
    """The frame of a group where a line ends, in place of a Placed element; frames() sets the box."""
    group_: object  # dsl.Group
    kind: object  # registry.GroupKind
    box: tuple = (0, 0, 0, 0)
    sym: object = field(default_factory=lambda: Symbol([], {}, (0, 0, 0, 0)))

    id = property(lambda self: self.group_.id)
    line = property(lambda self: self.group_.line)
    group = property(lambda self: self.group_.parent)  # as for an element: the group around it
    el = property(lambda self: self)


@dataclass
class End:
    el: Placed
    port: str | None  # None: hub centre, outline or auto port
    edge: bool = False  # ends on the outline
    auto: bool = False  # auto port: `side` and `pt` are set by attach()
    side: str | None = None
    pt: tuple | None = None
    free: bool = False  # attach chose the side

    def __str__(self):
        return self.el.id + (f".{self.port}" if self.port else "")


@dataclass
class Routed:
    conn: object  # dsl.Connection
    ck: object  # registry.ConnectionKind
    a: End
    b: End
    vias: list
    pts: list = field(default_factory=list)
    parts: list = field(default_factory=list)  # the connections that share this line, itself first

    @property
    def kind(self):
        return self.conn.kind

    @property
    def line(self):
        return self.conn.line

    @property
    def both(self):
        """A shared line that carries connections in both directions."""
        return any(p.a.el is not self.a.el for p in self.parts)

    @property
    def id(self):
        return f"{self.kind} {self.a} {'<->' if self.both else '->'} {self.b}"

    @property
    def name(self):
        return f"{self.id} (line {self.line})"

    @property
    def tail(self):
        return self.ck.head if self.both else self.ck.tail

    @property
    def head(self):
        return self.ck.head

    @property
    def heads(self):
        """Lengths of the shapes at the start and the end, 0 for none."""
        return tuple(HEADS[s][0] if s else 0 for s in (self.tail, self.head))

    def text(self, seg):
        """Label lines; a shared line has a row per connection, which carries the direction of its
        connection along the segment seg when the line carries both."""
        if not self.parts:
            return self.conn.label

        def mark(p):
            (x0, y0), (x1, y1) = seg if p.a.el is self.a.el else seg[::-1]
            dx, dy = x1 - x0, y1 - y0
            return MARKS[((dx > 0.5) - (dx < -0.5), (dy > 0.5) - (dy < -0.5))] if self.both else None
        return rows([(p.conn.label, mark(p)) for p in self.parts])


@dataclass
class Layout:
    """What the grid build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    elements: dict
    connections: list
    labels: list = field(default_factory=list)
    frames: list = field(default_factory=list)  # (box, dsl.Group, Label or None)
    scene: sc.Scene | None = None

    @property
    def statements(self):
        """One Routed per connection statement; the parts of a shared line share its points."""
        return sorted((p for r in self.connections for p in (r.parts or [r])), key=lambda p: p.line)

    def u(self, x, y):
        return f"{num(x / self.theme.grid)},{num(y / self.theme.grid)}"


# ---------------------------------------------------------------- positions and symbols

def positions(model, dtype, theme):
    """Placement in grid units: `at` of each element, or the placer's proposal."""
    els = list(model.elements.values())
    placed = [e for e in els if e.at is not None]
    if placed and len(placed) == len(els):
        if model.aligns:
            raise MgramError("align is a placer rule, which `at` on each element leaves without effect; "
                                 "remove it or the at", model.aligns[0][1])
        for u in els + list(model.groups.values()):
            if "col" in u.opts or "row" in u.opts:
                raise MgramError(f"{u.kind} {u.id}: col and row are placer hints, which `at` on each "
                                     f"element leaves without effect; remove them or the at", u.line)
        return Placement({e.id: e.at for e in els})
    if placed:
        e = next(e for e in els if e.at is None)
        raise MgramError(f"{e.kind} {e.id} has no 'at X,Y'; give each element a position or none "
                            f"(then the placer proposes all)", e.line)
    if dtype.placer is None:
        raise MgramError(f"{els[0].kind} {els[0].id} needs 'at X,Y': {dtype.name} has no placer", els[0].line)
    boxes = {e.id: tuple(v / theme.grid for v in place(e, dtype.elements[e.kind], (0, 0), theme).box) for e in els}
    return dtype.placer(model, dtype, boxes, theme)



def prepare(model, dtype, theme):
    """The model that the grid pipeline lays out: the type's own rewrite, then the bars sized."""
    model = dtype.prepare(model) if dtype.prepare else model
    return replace(model, elements=spans(model, dtype, theme))


def spans(model, dtype, theme):
    """Elements, each bar (kind with span) without w or h set as long across the flow as the elements on
    its side with more of them stand side by side."""
    down, out = downward(model, dtype), dict(model.elements)
    for e in model.elements.values():
        if not dtype.elements[e.kind].span or {"w", "h"} & set(e.opts):
            continue
        ext = 0
        for side in ({c.b.id for c in model.connections if c.a.id == e.id},
                     {c.a.id for c in model.connections if c.b.id == e.id}):
            boxes = [place(model.elements[v], dtype.elements[model.elements[v].kind], (0, 0), theme).box
                     for v in side - {e.id} if v in model.elements]
            ext = max(ext, sum((b[2] - b[0]) if down else (b[3] - b[1]) for b in boxes) / theme.grid
                      + SPACE * (len(boxes) - 1))
        out[e.id] = replace(e, opts={**e.opts, "w" if down else "h": f"{ext:g}", "~span": True}) if ext else e
    return out


def fit_bars(model, dtype, elements, theme):
    """Each bar that spans() sized runs, after placement, from the first to the last element on its
    fuller side, and at least to the centres of those on the other side; it stops a grid unit before
    the elements beside it."""
    g, down = theme.grid, downward(model, dtype)
    i = 0 if down else 1
    for e in model.elements.values():
        if "~span" not in e.opts:
            continue
        p = elements[e.id]
        sides = [[elements[v].box for v in side - {e.id} if v in elements]
                 for side in ({c.b.id for c in model.connections if c.a.id == e.id},
                              {c.a.id for c in model.connections if c.b.id == e.id})]
        full, other = sorted(sides, key=lambda bs: -sum(b[i + 2] - b[i] for b in bs))
        if not full:
            continue
        lo, hi = min(b[i] for b in full), max(b[i + 2] for b in full)
        for b in other:
            lo, hi = min(lo, (b[i] + b[i + 2]) / 2 - g), max(hi, (b[i] + b[i + 2]) / 2 + g)
        j, box = 1 - i, p.box
        for q in elements.values():
            b = q.box
            if q is not p and b[j] < box[j + 2] + g and b[j + 2] > box[j] - g:  # beside the bar
                if b[i + 2] <= box[i] + g:
                    lo = max(lo, b[i + 2] + g)
                elif b[i] >= box[i + 2] - g:
                    hi = min(hi, b[i] - g)
        lo, hi = math.ceil(lo / g * 2) * g / 2, math.floor(hi / g * 2) * g / 2
        mid, ext = (lo + hi) / 2 / g, (hi - lo) / g
        if ext < 2:
            continue
        at = (mid, p.y / g) if down else (p.x / g, mid)
        new = place(replace(e, opts={**e.opts, "w" if down else "h": f"{ext:g}"}), p.kind, at, theme)
        if not any(rect_ov(inset(new.box, -g / 2), q.box, 0) for q in elements.values() if q is not p):
            elements[e.id] = new

def make_symbol(kind, opts, line, grid):
    try:
        return kind.make(opts, grid)
    except (ValueError, KeyError) as e:
        raise MgramError(f"{kind.name}: {e.args[0] if e.args else e}", line) from None


def fit(kind, el, theme):
    """Symbol of a kind with compartments: the outline grows to fit them, on the half grid; w and h are
    minimums. The first compartment is centred and takes the room left over when it is the only one."""
    g, half, pad_y = theme.grid, theme.grid / 2, kind.pad_y
    sym = make_symbol(kind, el.opts, el.line, g)
    comps = [c for c in ([b for b in c if b.lines] for c in kind.content(el)) if c]
    if not comps:
        return sym
    sizes = [[block_size(b, theme) for b in c] for c in comps]
    heights = [sum(h for _, h in c) + 2 * pad_y for c in sizes]
    x0, y0, x1, y1 = sym.box
    w = max(x1 - x0, math.ceil((max(w for c in sizes for w, _ in c) + 2 * kind.pad) / half - 0.01) * half)
    h = max(y1 - y0, math.ceil(sum(heights) / half - 0.01) * half)
    sym = make_symbol(kind, {**el.opts, "w": w / g, "h": h / g}, el.line, g)
    x0, y0, x1, y1 = sym.box
    heights[-1 if len(comps) > 1 else 0] += h - sum(heights)
    y = y0
    for k, (comp, size, ch) in enumerate(zip(comps, sizes, heights)):
        if k:
            sym.prims.append(sc.Polyline([(x0, y), (x1, y)], "line"))
        top = y + (ch - sum(bh for _, bh in size)) / 2 if k == 0 else y + pad_y
        for b, (bw, bh) in zip(comp, size):
            bx = (x0 + x1) / 2 - bw / 2 if k == 0 else x0 + kind.pad
            sym.texts.append(Label(lbox(bx, top, bw, bh), b.lines, "middle" if k == 0 else "start", b.cls, False,
                                   el.id, el.line, el.id))
            top += bh
        y += ch
    return sym


def place(el, kind, at, theme):
    grid = theme.grid
    sym = fit(kind, el, theme) if kind.content else make_symbol(kind, el.opts, el.line, grid)
    rot = sym.rot if sym.rot is not None else el.opts.get("rot", 0)
    try:
        rot = int(rot)
    except ValueError:
        rot = -1
    if rot not in (0, 90, 180, 270):
        raise MgramError("rot must be 0, 90, 180 or 270", el.line)
    side = el.opts.get("label")
    if side is not None and side not in LABEL_SIDES:
        raise MgramError(f"label={side}, expected one of {', '.join(LABEL_SIDES)}", el.line)
    return Placed(el, kind, sym, at[0] * grid, at[1] * grid, rot, "mirror" in el.opts)


def end(ref, ck, elements, dtype, line):
    p = elements[ref.id]
    if isinstance(p, FrameEnd):
        return End(p, None, auto=True, side=ref.port)
    port = ref.port or p.kind.default_port
    if p.kind.auto_ports and port not in p.sym.ports and (port is None or port in SIDES):
        return End(p, None, auto=True, side=port)
    if port and port not in p.sym.ports:
        raise MgramError(f"{p.kind.name} {p.id} has no port '{port}' "
                            f"(ports: {', '.join(p.sym.ports) or 'none'})", line)
    if not port:
        if p.kind.hub:
            return End(p, None)
        if ck.name in p.kind.edge_ends:
            return End(p, None, edge=True)
        hint = f" (only {', '.join(p.kind.edge_ends)} lines end on its edge)" if p.kind.edge_ends else ""
        raise MgramError(f"'{ref}' needs a port: {', '.join(p.sym.ports) or 'none'}{hint}", line)
    fam = p.sym.ports[port].family
    if fam not in ck.families:
        raise MgramError(f"{ck.name} cannot connect to {dtype.families.get(fam, fam)} port {p.id}.{port}", line)
    return End(p, port)


def share(rs):
    if len(rs) > 1:
        rs[0].parts = rs
    return rs[0]


def connect(c, dtype, elements, grid):
    ck = dtype.connections[c.kind]
    a, b = end(c.a, ck, elements, dtype, c.line), end(c.b, ck, elements, dtype, c.line)
    if a.edge:
        a, b = b, a
    if a.edge:
        raise MgramError(f"{c.kind} between two outlines; give one end a port", c.line)
    return Routed(c, ck, a, b, [(x * grid, y * grid) for x, y in c.vias])


# ---------------------------------------------------------------- scene

def arrow(a, b, cls, at_end=False):
    (x0, y0), (x1, y1) = a, b
    d = math.dist(a, b) or 1
    ux, uy = (x1 - x0) / d, (y1 - y0) / d
    mx, my = (x1, y1) if at_end else ((x0 + x1) / 2 + ux * 5, (y0 + y1) / 2 + uy * 5)
    bx, by = mx - ux * 10, my - uy * 10
    return sc.Polygon([(mx, my), (bx - uy * 5, by + ux * 5), (bx + uy * 5, by - ux * 5)], cls)


def open_arrow(a, b, cls):
    """Open arrow head at b: two strokes."""
    d = math.dist(a, b) or 1
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    bx, by = b[0] - ux * 10, b[1] - uy * 10
    return sc.Polyline([(bx - uy * 5, by + ux * 5), b, (bx + uy * 5, by - ux * 5)], cls)


def head(name, a, b, cls):
    """Head of shape `name` with its tip at b, on the segment a-b; cls: style of a filled arrow."""
    if name == "arrow":
        return arrow(a, b, cls, at_end=True)
    if name == "open":
        return open_arrow(a, b, "head-open")
    d = math.dist(a, b) or 1
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d

    def at(along, side):  # along: back from b; side: to the left of the direction
        return b[0] - ux * along - uy * side, b[1] - uy * along + ux * side

    if name == "socket":
        r, (cx, cy) = BALL + 4, at(-BALL, 0)
        (x0, y0), (x1, y1) = (cx - uy * r, cy + ux * r), (cx + uy * r, cy - ux * r)
        return sc.Path(f"M{num(x0)},{num(y0)} A{r:g},{r:g} 0 0 1 {num(x1)},{num(y1)}", "head-open")
    if name == "triangle":
        return sc.Polygon([b, at(14, 7), at(14, -7)], "head-hollow")
    return sc.Polygon([b, at(9, 6), at(18, 0), at(9, -6)], "head-filled" if name == "filled-diamond" else "head-hollow")




def draw_label(scene, l, theme):
    if l.on_line:
        scene.add(sc.Rect(*l.box, "halo", line=l.line))
    x = {"start": l.box[0], "middle": (l.box[0] + l.box[2]) / 2, "end": l.box[2]}[l.anchor]
    for i, s in enumerate(l.lines):
        cls = " ".join(filter(None, ["t", "b" if l.bold_first and i == 0 else "", l.cls,
                                     "small" if l.bold_first and i else ""]))
        y = l.box[1] + theme.font_size - 1 + i * theme.line_height
        if l.halo and not l.inside:
            scene.add(sc.Text(x, y, s, cls + " halo", l.anchor, l.line))
        scene.add(sc.Text(x, y, s, cls, l.anchor, l.line))
    scene.labels.append(sc.LabelBox(l.box, l.lines, l.owner, l.line, l.inside, l.on_line))


def highlighted(prims, opts):
    return [replace(q, items=highlighted(q.items, opts)) if isinstance(q, sc.Group)
            else replace(q, cls=highlight(q.cls, opts)) for q in prims]


def draw_element(scene, p):
    prims = highlighted(p.sym.prims, p.el.opts) if "highlight" in p.el.opts else p.sym.prims
    scene.add(sc.Group(prims, p.x, p.y, p.rot, p.mirror, p.line))
    for gl in p.sym.glyphs:
        x, y = p.tf(gl.x, gl.y)
        k = 5.5 if "big" in gl.cls else 4
        scene.add(sc.Text(x, y + k, gl.text, gl.cls, "middle", p.line))
    link = p.el.opts.get("detail")
    if link:
        scene.add(*detail_marker(p.box, p.sym.round, p.line))
    scene.elements.append(sc.Shape(p.id, p.kind.name, p.box, p.line, p.sym.round, link))


def detail_marker(box, round=False, line=None):
    """Two stacked sheets inside the outline at the bottom, clear of lines: there is a detail diagram."""
    x0, y0, x1, y1 = box
    x, y = ((x0 + x1) / 2, y1 - 9) if round else (x1 - 10, y1 - 7)
    return [sc.Rect(x - 3, y - 7, x + 7, y + 1, "sym", 1, line=line),
            sc.Rect(x - 6, y - 4, x + 4, y + 4, "sym", 1, line=line)]


def frames(layout, grow=False):
    """Group frames, inner groups first: members' outlines and labels, the labels of lines between
    members, plus padding; with grow, at least the frames so far. The frame label sits above the
    members, as far left as the lines that enter the top members from above, the lines from outside to
    the members below them, and their labels allow; when the flow runs downwards, half a grid unit
    above them, so that a line from above can pass under the label to its port."""
    model, theme = layout.model, layout.theme
    pad, out = theme.grid / 2, {}
    least = {g.id: box for box, g, _ in layout.frames} if grow else {}
    stub = theme.grid / 2 if downward(model, layout.dtype) else 0  # lines enter from above, below the label
    entries = [(e.pt, e.el.id, o.el.id) for r in layout.connections for e, o in ((r.a, r.b), (r.b, r.a))
               if e.pt and e.side == "n"]

    def within(v, gid):
        return gid in chain(model.groups, parent(model, v))

    def depth(g):
        return 0 if not g.parent else 1 + depth(model.groups[g.parent])

    for g in sorted(model.groups.values(), key=depth, reverse=True):
        boxes = []
        for m in g.members:
            if m in out:
                boxes.append(out[m][0])
            elif m in layout.elements:
                boxes.append(layout.elements[m].box)
                boxes += [l.box for l in layout.labels if l.owner == m]
        boxes += [l.box for l in layout.labels if l.ends and {parent(model, e) for e in l.ends} == {g.id}]
        if not boxes:
            raise MgramError(f"group '{g.id}' has no members", g.line)
        x0, y0, x1, y1 = union(boxes)
        w, h = label_size(g.label, theme, True) if g.label else (-12, 0)
        wide = max(0, w + 12 - (x1 - x0 + 2 * pad)) / 2
        box = (x0 - pad - wide, y0 - pad - h - (stub if g.label else 0), x1 + pad + wide, y1 + pad)
        if g.id in least:
            box = union([box, least[g.id]])
        lab = None
        if g.label:  # the leftmost place on the top border that leaves the lines from above free
            steps = range(int((box[2] - box[0] - 12 - w) / pad) + 1)
            x = next((x for x in (box[0] + 6 + k * pad for k in steps)
                      if not any(x - 12 < px < x + w + 12 and (i == g.id or within(i, g.id) and (
                                 y0 - pad < py < y0 + pad or not within(o, g.id))) for (px, py), i, o in entries)
                      and not any(rect_ov(lbox(x, box[1] + 4, w, h), l.box, 0) for l in layout.labels if l.ends)),
                     box[0] + 6)
            lab = Label(lbox(x, box[1] + 4, w, h), g.label, "start", "muted", True, g.id, g.line)
        out[g.id] = (box, g, lab)
    return [out[g] for g in model.groups if g in out]


def follow_frames(layout):
    """Lines that end on a frame follow its border to the final frame size."""
    boxes = {gr.id: box for box, gr, _ in layout.frames}
    for r in layout.connections:
        for e, k in ((r.a, 0), (r.b, -1)):
            if isinstance(e.el, FrameEnd):
                e.el.box = box = boxes[e.el.id]
                x, y = r.pts[k]
                r.pts[k] = {"n": (x, box[1]), "s": (x, box[3]), "w": (box[0], y), "e": (box[2], y)}[e.side]


def legend(scene, dtype, kinds, theme):
    used = [k for k in dtype.connections.values() if k.legend and k.name in kinds] or \
        [k for k in dtype.connections.values() if k.legend]
    bb = scene.bounds()
    x, y, x_max = bb[0], bb[3] + 28, max(bb[2], bb[0] + 420)
    for k in used:
        n = 28 + sum(HEADS[h][0] for h in (k.tail, k.head) if h)
        w = n + 6 + width(k.legend, theme.small_size) + 22
        if x + w > x_max and x > bb[0]:
            x, y = bb[0], y + theme.line_height + 6
        a, b = (x, y), (x + n, y)
        scene.add(sc.Polyline(trim([a, b], HEADS[k.tail][1] if k.tail else 0, HEADS[k.head][1] if k.head else 0),
                              k.style), sc.Text(x + n + 6, y + 4, k.legend, "t small"))
        scene.add(*[head(h, p, q, k.arrow_style) for h, p, q in ((k.head, a, b), (k.tail, b, a)) if h])
        scene.extents.append((x, y - 8, x + w - 22, y + 6))
        x += w


def emit(layout, title, show_legend, marks=()):
    model, theme, dtype = layout.model, layout.theme, layout.dtype
    scene = sc.Scene(title, model.size, model.size_line)
    for r in sorted(layout.connections, key=lambda r: r.ck.layer):
        ck = r.ck
        cut = [HEADS[s][1] if s else 0 for s in (r.tail, r.head)]
        line = trim(r.pts, *cut)
        gaps = [l.box for l in layout.labels if l.on_line and l.owner == r.name]
        for pts, cls, ends in ((r.pts, "gap", r.heads), (line, ck.style, [h - c for h, c in zip(r.heads, cut)])):
            d = rounded(pts, theme.corner_radius, ends, gaps)
            scene.add(sc.Path(d, cls, r.line) if d else sc.Polyline(pts, cls, r.line))
        heads = []
        if "flow" in r.conn.opts:
            a, b = max(zip(r.pts, r.pts[1:]), key=lambda s: math.dist(*s))
            heads.append(arrow(a, b, ck.arrow_style))
        if r.head:
            heads.append(head(r.head, r.pts[-2], r.pts[-1], ck.arrow_style))
        if r.tail:
            heads.append(head(r.tail, r.pts[1], r.pts[0], ck.arrow_style))
        for m in heads:
            m.line = r.line
        scene.add(*heads)
        scene.lines.append(sc.Wire(r.id, r.kind, r.pts, r.line, (r.a.el.id, r.b.el.id),
                                   r.heads))
    for box, g, _ in layout.frames:
        scene.add(sc.Rect(*box, dtype.groups[g.kind].style, rx=6, line=g.line))
        scene.frames.append(sc.Frame(g.id, g.kind, box, g.line, list(g.members)))
    for p in layout.elements.values():
        draw_element(scene, p)
    for x, y, t, anchor in marks:
        scene.extents.append((x - 30, y - 10, x + 30, y + 4))
        scene.add(sc.Text(x, y, t, "t small muted", anchor))
    for l in layout.labels:
        draw_label(scene, l, theme)
    if show_legend:
        legend(scene, dtype, {r.kind for r in layout.connections}, theme)
    layout.scene = scene
    return scene


PASSES = 3  # routings again after the first, while the frames of line ends still grow


def lines(layout, grow=False):
    """Routes and the labels that size the frames, against the frames so far."""
    g, model, dtype = layout.theme.grid, layout.model, layout.dtype
    layout.frames = frames(layout, grow)
    ends = {gr.id: FrameEnd(gr, dtype.groups[gr.kind], box) for box, gr, _ in layout.frames}
    conns = [connect(c, dtype, {**ends, **layout.elements}, g) for c in model.connections]
    layout.connections = [share([conns[i] for i in line]) for line in shared_lines(model, dtype)]
    attach(layout.connections, g, "v" if downward(model, dtype) else "h")
    layout.frames = frames(layout, grow)
    route_all(layout)
    place_element_labels(layout)
    place_end_labels(layout)
    place_line_labels(layout, inside=True)
    layout.frames = frames(layout, grow)


def build(model, dtype, theme, title="diagram"):
    model = prepare(model, dtype, theme)
    p = positions(model, dtype, theme)
    elements = {i: place(e, dtype.elements[e.kind], p.positions[i], theme) for i, e in model.elements.items()}
    fit_bars(model, dtype, elements, theme)
    layout = Layout(model, dtype, theme, elements, [])
    lines(layout)
    for _ in range(PASSES):
        routed = {e.id: e.box for r in layout.connections for e in (r.a.el, r.b.el) if isinstance(e, FrameEnd)}
        if all(box == routed[gr.id] for box, gr, _ in layout.frames if gr.id in routed):
            break
        layout = Layout(model, dtype, theme, elements, [], frames=layout.frames)
        lines(layout, grow=True)
    follow_frames(layout)
    layout.labels += [lab for _, _, lab in layout.frames if lab]
    place_line_labels(layout, inside=False)
    return emit(layout, title, "legend" in model.flags), layout


def catalog(dtype, theme, cols=5):
    """All element kinds of a type in their rot=0 orientation, with port names and the legend."""
    from .dsl import Element, Model
    g, kinds = theme.grid, list(dtype.elements.values())
    model = Model(dtype.name, {"legend"})
    boxes = [place(Element(k.name, k.name, None, {}, [], 0), k, (0, 0), theme).sym.box for k in kinds]
    rows = [boxes[r:r + cols] for r in range(0, len(boxes), cols)]
    heights = [max(b[3] - b[1] for b in row) for row in rows]
    layout = Layout(model, dtype, theme, {}, [])
    marks = []
    for i, k in enumerate(kinds):
        r, (_, y0, _, y1) = i // cols, boxes[i]
        mid = sum(h + 5 * g for h in heights[:r]) + 1.5 * g + heights[r] / 2
        el = Element(k.name, k.name, ((i % cols) * 10 + 5, (mid - (y0 + y1) / 2) / g), {}, [], 0)
        p = layout.elements[k.name] = place(el, k, el.at, theme)
        south, ports = False, list(p.sym.ports)
        if k.hub and ports:
            ports = [next((n for n in ports if p.port(n)[2] > 0), ports[0])]
        for name in ports:
            x, y, nx, ny = p.port(name)
            south |= ny > 0
            marks.append((x + nx * 6, y + ny * 9 + (4 if ny >= 0 else 0) - (2 if ny < 0 else 0),
                          " ".join(p.sym.ports) if k.hub else name,
                          "start" if nx > 0 else "end" if nx < 0 else "middle"))
        x0, _, x1, y1 = p.box
        lines = [k.name, k.title] if k.title else [k.name]
        w, h = label_size(lines, theme, True)
        layout.labels.append(Label(lbox((x0 + x1) / 2 - w / 2, y1 + (20 if south else 8), w, h), lines,
                                   "middle", "", True, k.name, 0))
    place_element_labels(layout)  # the content of a kind with compartments
    return emit(layout, f"{dtype.name} catalog", True, marks)
