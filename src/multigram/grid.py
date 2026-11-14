"""Default build, the grid pipeline: symbols with ports, orthogonal routing, labels, group frames, legend."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import scene as sc
from .dsl import MultigramError
from .geometry import collinear, lbox, rect_ov, seg_hits, union
from .text import width

LABEL_SIDES = ("s", "n", "e", "w", "se", "ne", "sw", "nw")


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
    port: str | None  # None: hub centre or outline
    edge: bool = False  # ends on the outline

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
class Label:
    box: tuple
    lines: list
    anchor: str
    cls: str
    bold_first: bool
    owner: str
    line: int
    inside: str | None = None


@dataclass
class Layout:
    """What the grid build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    elements: dict
    connections: list
    labels: list = field(default_factory=list)
    scene: sc.Scene | None = None

    def u(self, x, y):
        return f"{_f(x / self.theme.grid)},{_f(y / self.theme.grid)}"


def _f(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- positions and symbols

def positions(model, dtype):
    els = list(model.elements.values())
    placed = [e for e in els if e.at is not None]
    if len(placed) == len(els):
        return {e.id: e.at for e in els}
    if placed:
        e = next(e for e in els if e.at is None)
        raise MultigramError(f"{e.kind} {e.id} has no 'at X,Y'; give each element a position or none "
                            f"(then the placer proposes all)", e.line)
    if dtype.placer is None:
        raise MultigramError(f"{els[0].kind} {els[0].id} needs 'at X,Y': {dtype.name} has no placer", els[0].line)
    pos = dtype.placer(model)
    return {e.id: pos[e.id] for e in els}


def make_symbol(kind, opts, line):
    try:
        return kind.make(opts)
    except (ValueError, KeyError) as e:
        raise MultigramError(f"{kind.name}: {e.args[0] if e.args else e}", line) from None


def place(el, kind, at, grid):
    sym = make_symbol(kind, el.opts, el.line)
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


# ---------------------------------------------------------------- routing

def leg(cur, t, fa, la, grid):
    """Orthogonal points from cur to t; fa/la: axis ('h'/'v') of the first/last segment or None."""
    (x0, y0), (x1, y1) = cur, t
    if abs(x0 - x1) < 0.5 or abs(y0 - y1) < 0.5:
        return [t]
    fa = fa or ({"h": "v", "v": "h"}[la] if la else "h")
    la = la or ("v" if fa == "h" else "h")
    if fa != la:
        return [(x1, y0) if fa == "h" else (x0, y1), t]
    if fa == "h":
        m = round((x0 + x1) / grid) * grid / 2
        return [(m, y0), (m, y1), t]
    m = round((y0 + y1) / grid) * grid / 2
    return [(x0, m), (x1, m), t]


def to_box(cur, box, fa):
    (x, y), (x0, y0, x1, y1) = cur, box
    if x0 <= x <= x1 and not y0 <= y <= y1:
        return [(x, y0 if y < y0 else y1)]
    if y0 <= y <= y1 and not x0 <= x <= x1:
        return [(x0 if x < x0 else x1, y)]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if fa == "h":
        return [(cx, y), (cx, y0 if y < y0 else y1)]
    return [(x, cy), (x0 if x < x0 else x1, cy)]


def endpoint(e):
    if e.port is None:
        return (e.el.x, e.el.y), None
    x, y, nx, ny = e.el.port(e.port)
    return (x, y), ("h" if nx else "v")


def route(r, grid):
    start, fa = endpoint(r.a)
    pts = [start]
    for v in r.vias:
        pts += leg(pts[-1], v, fa if len(pts) == 1 else None, None, grid)
    if r.b.edge:
        last = None if len(pts) == 1 else ("h" if abs(pts[-1][1] - pts[-2][1]) < 0.5 else "v")
        pts += to_box(pts[-1], r.b.el.box, fa if len(pts) == 1 else last)
    else:
        stop, la = endpoint(r.b)
        pts += leg(pts[-1], stop, fa if len(pts) == 1 else None, la, grid)
    out = [pts[0]]
    for q in pts[1:]:
        if math.dist(q, out[-1]) < 0.5:
            continue
        if len(out) >= 2 and collinear(out[-2], out[-1], q):
            out[-1] = q
        else:
            out.append(q)
    r.pts = out


# ---------------------------------------------------------------- labels

def label_size(lines, theme, bold_first):
    w = max((width(s, theme.font_size, True) if bold_first and i == 0
             else width(s, theme.small_size if bold_first else theme.font_size)
             for i, s in enumerate(lines)), default=0)
    return w, len(lines) * theme.line_height


def place_labels(layout):
    theme, labels = layout.theme, layout.labels
    segs = [(a, b) for r in layout.connections for a, b in zip(r.pts, r.pts[1:])]
    boxes = [p.box for p in layout.elements.values() if not p.kind.hub]

    def hits(box, others):
        return (sum(rect_ov(box, b, 1) for b in others) + sum(rect_ov(box, l.box, 1) for l in labels)
                + sum(seg_hits(a, b, box) for a, b in segs))

    for p in layout.elements.values():
        if not p.el.label:
            continue
        w, h = label_size(p.el.label, theme, True)
        x0, y0, x1, y1 = p.box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if p.kind.label_inside:
            labels.append(Label(lbox(cx - w / 2, cy - h / 2, w, h), p.el.label, "middle", "", True, p.id,
                                p.line, p.id))
            continue
        d = 5
        cand = {"s": ((cx - w / 2, y1 + d), "middle"), "n": ((cx - w / 2, y0 - d - h), "middle"),
                "e": ((x1 + d + 2, cy - h / 2), "start"), "w": ((x0 - d - 2 - w, cy - h / 2), "end"),
                "se": ((x1 + d, y1 + d), "start"), "ne": ((x1 + d, y0 - d - h), "start"),
                "sw": ((x0 - d - w, y1 + d), "end"), "nw": ((x0 - d - w, y0 - d - h), "end")}
        side = p.el.opts.get("label")
        order = [side] if side else list(p.kind.label_order or cand)
        others = [b for b in boxes if b != p.box]
        pick = min(order, key=lambda k: hits(lbox(*cand[k][0], w, h), others))
        (lx, ly), anchor = cand[pick]
        labels.append(Label(lbox(lx, ly, w, h), p.el.label, anchor, "", True, p.id, p.line))
    for r in layout.connections:
        if not r.conn.label:
            continue
        w, h = label_size(r.conn.label, theme, False)
        cands = []
        for a, b in sorted(zip(r.pts, r.pts[1:]), key=lambda s: -math.dist(*s)):
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            if abs(a[1] - b[1]) < 0.5:
                cands += [(mx - w / 2, my - 5 - h), (mx - w / 2, my + 5)]
            else:
                cands += [(mx + 6, my - h / 2), (mx - 6 - w, my - h / 2)]
        pick = min(cands, key=lambda q: hits(lbox(*q, w, h), boxes))
        labels.append(Label(lbox(*pick, w, h), r.conn.label, "start", "muted", False, r.name, r.line))
    g = theme.grid
    for t in layout.model.texts:
        w, h = label_size(t.label, theme, False)
        labels.append(Label(lbox(t.at[0] * g, t.at[1] * g - h / 2, w, h), t.label, "start", "muted", False,
                            "text", t.line))


# ---------------------------------------------------------------- scene

def arrow(a, b, cls, at_end=False):
    (x0, y0), (x1, y1) = a, b
    d = math.dist(a, b) or 1
    ux, uy = (x1 - x0) / d, (y1 - y0) / d
    mx, my = (x1, y1) if at_end else ((x0 + x1) / 2 + ux * 5, (y0 + y1) / 2 + uy * 5)
    bx, by = mx - ux * 10, my - uy * 10
    return sc.Polygon([(mx, my), (bx - uy * 5, by + ux * 5), (bx + uy * 5, by - ux * 5)], cls)


def draw_label(scene, l, theme):
    x = {"start": l.box[0], "middle": (l.box[0] + l.box[2]) / 2, "end": l.box[2]}[l.anchor]
    for i, s in enumerate(l.lines):
        cls = " ".join(filter(None, ["t", "b" if l.bold_first and i == 0 else "", l.cls,
                                     "small" if l.bold_first and i else ""]))
        y = l.box[1] + theme.font_size - 1 + i * theme.line_height
        scene.add(sc.Text(x, y, s, cls + " halo", l.anchor, l.line), sc.Text(x, y, s, cls, l.anchor, l.line))
    scene.labels.append(sc.LabelBox(l.box, l.lines, l.owner, l.line, l.inside))


def draw_element(scene, p):
    scene.add(sc.Group(p.sym.prims, p.x, p.y, p.rot, p.mirror, p.line))
    for gl in p.sym.glyphs:
        x, y = p.tf(gl.x, gl.y)
        k = 5.5 if "big" in gl.cls else 4
        scene.add(sc.Text(x, y + k, gl.text, gl.cls, "middle", p.line))
    scene.elements.append(sc.Shape(p.id, p.kind.name, p.box, p.line))


def frames(layout):
    """Group frames, inner groups first: members' outlines and labels plus padding."""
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
        if not boxes:
            raise MultigramError(f"group '{g.id}' has no members", g.line)
        x0, y0, x1, y1 = union(boxes)
        top = pad + (len(g.label) * theme.line_height if g.label else 0)
        box = (x0 - pad, y0 - top, x1 + pad, y1 + pad)
        lab = None
        if g.label:
            w, h = label_size(g.label, theme, True)
            lab = Label(lbox(box[0] + 6, box[1] + 4, w, h), g.label, "start", "muted", True, g.id, g.line)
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
    for box, g, lab in frames(layout):
        scene.add(sc.Rect(*box, dtype.groups[g.kind].style, rx=6, line=g.line))
        scene.frames.append(sc.Frame(g.id, g.kind, box, g.line, list(g.members)))
        if lab:
            layout.labels.append(lab)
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
    pos = positions(model, dtype)
    elements = {i: place(e, dtype.elements[e.kind], pos[i], g) for i, e in model.elements.items()}
    layout = Layout(model, dtype, theme, elements, [connect(c, dtype, elements, g) for c in model.connections])
    for r in layout.connections:
        route(r, g)
    place_labels(layout)
    return emit(layout, title, "legend" in model.flags), layout


def catalog(dtype, theme, cols=5):
    """All element kinds of a type in their rot=0 orientation, with port names and the legend."""
    from .dsl import Element, Model
    g, kinds = theme.grid, list(dtype.elements.values())
    model = Model(dtype.name, {"legend"})
    boxes = [make_symbol(k, {}, 0).box for k in kinds]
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
