"""Default build, the grid pipeline: positions, symbols with ports, routing, labels, group frames, legend."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import scene as sc
from .dsl import MultigramError
from .geometry import lbox, num, union
from .labels import SIDES as LABEL_SIDES, Label, label_size, place_element_labels, place_line_labels
from .place import Placement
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
class End:
    el: Placed
    port: str | None  # None: hub centre, outline or auto port
    edge: bool = False  # ends on the outline
    auto: bool = False  # auto port: `side` and `pt` are set by attach()
    side: str | None = None
    pt: tuple | None = None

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

    @property
    def kind(self):
        return self.conn.kind

    @property
    def line(self):
        return self.conn.line

    @property
    def name(self):
        return f"{self.kind} {self.a} -> {self.b} (line {self.line})"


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

    def u(self, x, y):
        return f"{num(x / self.theme.grid)},{num(y / self.theme.grid)}"


# ---------------------------------------------------------------- positions and symbols

def positions(model, dtype, theme):
    """Placement in grid units: `at` of each element, or the placer's proposal."""
    els = list(model.elements.values())
    placed = [e for e in els if e.at is not None]
    if placed and len(placed) == len(els):
        for u in els + list(model.groups.values()):
            if "col" in u.opts or "row" in u.opts:
                raise MultigramError(f"{u.kind} {u.id}: col and row are placer hints, which `at` on each "
                                     f"element leaves without effect; remove them or the at", u.line)
        return Placement({e.id: e.at for e in els})
    if placed:
        e = next(e for e in els if e.at is None)
        raise MultigramError(f"{e.kind} {e.id} has no 'at X,Y'; give each element a position or none "
                            f"(then the placer proposes all)", e.line)
    if dtype.placer is None:
        raise MultigramError(f"{els[0].kind} {els[0].id} needs 'at X,Y': {dtype.name} has no placer", els[0].line)
    g = theme.grid
    boxes = {e.id: tuple(v / g for v in place(e, dtype.elements[e.kind], (0, 0), g).box) for e in els}
    return dtype.placer(model, dtype, boxes, theme)


def make_symbol(kind, opts, line, grid):
    try:
        return kind.make(opts, grid)
    except (ValueError, KeyError) as e:
        raise MultigramError(f"{kind.name}: {e.args[0] if e.args else e}", line) from None


def place(el, kind, at, grid):
    sym = make_symbol(kind, el.opts, el.line, grid)
    rot = sym.rot if sym.rot is not None else el.opts.get("rot", 0)
    try:
        rot = int(rot)
    except ValueError:
        rot = -1
    if rot not in (0, 90, 180, 270):
        raise MultigramError("rot must be 0, 90, 180 or 270", el.line)
    side = el.opts.get("label")
    if side is not None and side not in LABEL_SIDES:
        raise MultigramError(f"label={side}, expected one of {', '.join(LABEL_SIDES)}", el.line)
    return Placed(el, kind, sym, at[0] * grid, at[1] * grid, rot, "mirror" in el.opts)


def end(ref, ck, elements, dtype, line):
    p = elements[ref.id]
    port = ref.port or p.kind.default_port
    if p.kind.auto_ports and port not in p.sym.ports and (port is None or port in SIDES):
        return End(p, None, auto=True, side=port)
    if port and port not in p.sym.ports:
        raise MultigramError(f"{p.kind.name} {p.id} has no port '{port}' "
                            f"(ports: {', '.join(p.sym.ports) or 'none'})", line)
    if not port:
        if p.kind.hub:
            return End(p, None)
        if ck.name in p.kind.edge_ends:
            return End(p, None, edge=True)
        hint = f" (only {', '.join(p.kind.edge_ends)} lines end on its edge)" if p.kind.edge_ends else ""
        raise MultigramError(f"'{ref}' needs a port: {', '.join(p.sym.ports) or 'none'}{hint}", line)
    fam = p.sym.ports[port].family
    if fam not in ck.families:
        raise MultigramError(f"{ck.name} cannot connect to {dtype.families.get(fam, fam)} port {p.id}.{port}", line)
    return End(p, port)


def connect(c, dtype, elements, grid):
    ck = dtype.connections[c.kind]
    a, b = end(c.a, ck, elements, dtype, c.line), end(c.b, ck, elements, dtype, c.line)
    if a.edge:
        a, b = b, a
    if a.edge:
        raise MultigramError(f"{c.kind} between two outlines; give one end a port", c.line)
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


def draw_label(scene, l, theme):
    if l.on_line:
        scene.add(sc.Rect(*l.box, "halo"))
    x = {"start": l.box[0], "middle": (l.box[0] + l.box[2]) / 2, "end": l.box[2]}[l.anchor]
    for i, s in enumerate(l.lines):
        cls = " ".join(filter(None, ["t", "b" if l.bold_first and i == 0 else "", l.cls,
                                     "small" if l.bold_first and i else ""]))
        y = l.box[1] + theme.font_size - 1 + i * theme.line_height
        scene.add(sc.Text(x, y, s, cls + " halo", l.anchor, l.line), sc.Text(x, y, s, cls, l.anchor, l.line))
    scene.labels.append(sc.LabelBox(l.box, l.lines, l.owner, l.line, l.inside, l.on_line))


def draw_element(scene, p):
    scene.add(sc.Group(p.sym.prims, p.x, p.y, p.rot, p.mirror, p.line))
    for gl in p.sym.glyphs:
        x, y = p.tf(gl.x, gl.y)
        k = 5.5 if "big" in gl.cls else 4
        scene.add(sc.Text(x, y + k, gl.text, gl.cls, "middle", p.line))
    link = p.el.opts.get("detail")
    if link:
        scene.add(*detail_marker(p.box, p.sym.round))
    scene.elements.append(sc.Shape(p.id, p.kind.name, p.box, p.line, p.sym.round, link))


def detail_marker(box, round=False):
    """Two stacked sheets inside the outline at the bottom, clear of lines: there is a detail diagram."""
    x0, y0, x1, y1 = box
    x, y = ((x0 + x1) / 2, y1 - 9) if round else (x1 - 10, y1 - 7)
    return [sc.Rect(x - 3, y - 7, x + 7, y + 1, "sym", 1), sc.Rect(x - 6, y - 4, x + 4, y + 4, "sym", 1)]


def frames(layout):
    """Group frames, inner groups first: members' outlines and labels, the labels of lines between
    members, plus padding. The frame label sits above the members, or beside them with the flag
    vertical, where lines enter from above."""
    model, theme = layout.model, layout.theme
    pad, out = theme.grid / 2, {}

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
        boxes += [l.box for l in layout.labels if l.ends and {layout.elements[e].el.group for e in l.ends} == {g.id}]
        if not boxes:
            raise MultigramError(f"group '{g.id}' has no members", g.line)
        x0, y0, x1, y1 = union(boxes)
        w, h = label_size(g.label, theme, True) if g.label else (-12, 0)
        if "vertical" in model.flags:
            box = (x0 - pad - w - 12, y0 - pad, x1 + pad, max(y1 + pad, y0 - pad + h + 8))
        else:
            wide = max(0, w + 12 - (x1 - x0 + 2 * pad)) / 2
            box = (x0 - pad - wide, y0 - pad - h, x1 + pad + wide, y1 + pad)
        lab = Label(lbox(box[0] + 6, box[1] + 4, w, h), g.label, "start", "muted", True, g.id, g.line) \
            if g.label else None
        out[g.id] = (box, g, lab)
    return [out[g] for g in model.groups if g in out]


def legend(scene, dtype, kinds, theme):
    used = [k for k in dtype.connections.values() if k.legend and k.name in kinds] or \
        [k for k in dtype.connections.values() if k.legend]
    bb = scene.bounds()
    x, y, x_max = bb[0], bb[3] + 28, max(bb[2], bb[0] + 420)
    for k in used:
        w = 34 + width(k.legend, theme.small_size) + 22
        if x + w > x_max and x > bb[0]:
            x, y = bb[0], y + theme.line_height + 6
        scene.add(sc.Polyline([(x, y), (x + 28, y)], k.style), sc.Text(x + 34, y + 4, k.legend, "t small"))
        scene.extents.append((x, y - 8, x + w - 22, y + 6))
        x += w


def emit(layout, title, show_legend, marks=()):
    model, theme, dtype = layout.model, layout.theme, layout.dtype
    scene = sc.Scene(title, model.size, model.size_line)
    for box, g, _ in layout.frames:
        scene.add(sc.Rect(*box, dtype.groups[g.kind].style, rx=6, line=g.line))
        scene.frames.append(sc.Frame(g.id, g.kind, box, g.line, list(g.members)))
    for r in sorted(layout.connections, key=lambda r: r.ck.layer):
        scene.add(sc.Polyline(r.pts, "gap", r.line), sc.Polyline(r.pts, r.ck.style, r.line))
        if "flow" in r.conn.opts:
            a, b = max(zip(r.pts, r.pts[1:]), key=lambda s: math.dist(*s))
            scene.add(arrow(a, b, r.ck.arrow_style))
        if r.ck.arrow == "end":
            scene.add(arrow(r.pts[-2], r.pts[-1], r.ck.arrow_style, at_end=True))
        scene.lines.append(sc.Wire(f"{r.kind} {r.a} -> {r.b}", r.kind, r.pts, r.line, (r.a.el.id, r.b.el.id)))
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


def build(model, dtype, theme, title="diagram"):
    g = theme.grid
    p = positions(model, dtype, theme)
    elements = {i: place(e, dtype.elements[e.kind], p.positions[i], g) for i, e in model.elements.items()}
    layout = Layout(model, dtype, theme, elements, [connect(c, dtype, elements, g) for c in model.connections])
    attach(layout.connections, g, "v" if "vertical" in model.flags else "h")
    layout.frames = frames(layout)
    route_all(layout)
    place_element_labels(layout)
    place_line_labels(layout, inside=True)
    layout.frames = frames(layout)
    layout.labels += [lab for _, _, lab in layout.frames if lab]
    place_line_labels(layout, inside=False)
    return emit(layout, title, "legend" in model.flags), layout


def catalog(dtype, theme, cols=5):
    """All element kinds of a type in their rot=0 orientation, with port names and the legend."""
    from .dsl import Element, Model
    g, kinds = theme.grid, list(dtype.elements.values())
    model = Model(dtype.name, {"legend"})
    boxes = [make_symbol(k, {}, 0, g).box for k in kinds]
    rows = [boxes[r:r + cols] for r in range(0, len(boxes), cols)]
    heights = [max(b[3] - b[1] for b in row) for row in rows]
    layout = Layout(model, dtype, theme, {}, [])
    marks = []
    for i, k in enumerate(kinds):
        r, (_, y0, _, y1) = i // cols, boxes[i]
        mid = sum(h + 5 * g for h in heights[:r]) + 1.5 * g + heights[r] / 2
        el = Element(k.name, k.name, ((i % cols) * 10 + 5, (mid - (y0 + y1) / 2) / g), {}, [], 0)
        p = layout.elements[k.name] = place(el, k, el.at, g)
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
    return emit(layout, f"{dtype.name} catalog", True, marks)
