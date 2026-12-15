# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Architecture stack diagrams: nested layers, rows, groups, blocks, and cross-cutting aside bands."""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import scene as sc
from ..dsl import MgramError, anonymous
from ..geometry import lbox
from ..grid import detail_marker
from ..registry import Check, DiagramType, ElementKind, GroupKind
from ..text import width

PAD = 6  # px: inner padding of a layer, group or aside
GAP = 8  # px: between sibling blocks and groups (spacing check needs >= min_space)
LAYER_GAP = 6  # px: between layers, and between the layers and an aside
BLOCK_PAD = 6  # px: text inset of a block
HEAD_TOP, HEAD_BOT = 5, 3  # px: vertical padding around a group header
TITLE_CAP = 0.2  # largest share of the layer width for the layer title column
RX_FRAME, RX_BLOCK = 6, 4  # px: corner radii
ASIDE_W = 18  # default width share (%) of an aside column


@dataclass
class Layout:
    """What the stack build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    layers: list = field(default_factory=list)
    asides: list = field(default_factory=list)
    issues: dict = field(default_factory=lambda: {"empty": []})
    scene: sc.Scene | None = None


def name(u):
    return u.label[0] if u.label else u.kind if anonymous(u) else u.id


def pos_int(val, opt, line, lo=1, hi=None):
    if val is True:
        raise MgramError(f"{opt} needs an integer value, e.g. '{opt}=2'", line)
    try:
        n = int(val)
    except ValueError as e:
        raise MgramError(f"{opt} must be an integer, got '{val}'", line) from e
    if n < lo or (hi is not None and n > hi):
        bound = f"{lo}..{hi}" if hi is not None else f">= {lo}"
        raise MgramError(f"{opt} must be {bound}, got {n}", line)
    return n


def check_flags(u, flags):
    for f in flags:
        if f in u.opts and u.opts[f] is not True:
            raise MgramError(f"{f} is a flag: write '{f}' without a value", u.line)
    if "highlight" in u.opts and "shade" in u.opts:
        raise MgramError(f"a {u.kind} is highlight or shade, not both", u.line)


def parse(lay):
    model = lay.model
    for g in model.groups.values():
        if g.kind == "layer":
            if g.parent:
                raise MgramError("a layer stands at the top level; use 'group' to nest inside a layer", g.line)
            check_flags(g, ("highlight", "shade"))
            if "cols" in g.opts:
                pos_int(g.opts["cols"], "cols", g.line)
        elif g.kind == "aside":
            if g.parent:
                raise MgramError("an aside stands at the top level alongside the layers", g.line)
            check_flags(g, ("highlight", "shade", "left"))
            if "w" in g.opts:
                pos_int(g.opts["w"], "w", g.line, lo=10, hi=50)
        elif g.kind == "group":
            if not g.parent:
                raise MgramError("a group belongs inside a layer, group, row or aside", g.line)
            check_flags(g, ("highlight", "shade"))
            if "span" in g.opts:
                pos_int(g.opts["span"], "span", g.line)
            if "cols" in g.opts:
                pos_int(g.opts["cols"], "cols", g.line)
        elif g.kind == "row":
            if not g.parent:
                raise MgramError("a row belongs inside a layer, group or aside", g.line)
            if model.groups[g.parent].kind == "row":
                raise MgramError("a row cannot be nested directly inside another row", g.line)
            if g.label:
                raise MgramError("a row takes no label; use 'group : Name { ... }' for a titled container", g.line)
    for e in model.elements.values():
        if not e.group:
            raise MgramError("a block belongs inside a layer, group, row or aside", e.line)
        check_flags(e, ("highlight", "shade"))
        if "span" in e.opts:
            pos_int(e.opts["span"], "span", e.line)
    lay.layers = sorted((g for g in model.groups.values() if g.kind == "layer"), key=lambda u: u.line)
    lay.asides = sorted((g for g in model.groups.values() if g.kind == "aside"), key=lambda u: u.line)
    if not lay.layers:
        raise MgramError("a stack diagram needs a layer: 'layer : Name {' ... '}'", 1)
    if sum(1 for a in lay.asides if "left" in a.opts) > 1 or sum(1 for a in lay.asides if "left" not in a.opts) > 1:
        raise MgramError("at most one left aside and one right aside are allowed", lay.asides[-1].line)
    total_aside = sum(int(a.opts.get("w", ASIDE_W)) for a in lay.asides)
    if total_aside > 60:
        raise MgramError(f"aside widths total {total_aside}%, leaving too little room for the layers",
                         lay.asides[-1].line)


def semantics(lay):
    for g in sorted(lay.model.groups.values(), key=lambda u: u.line):
        if not g.members:
            lay.issues["empty"].append((g.line, f"{g.kind} {name(g)} is empty",
                                        f"add a block to {name(g)} or remove it"))


def wrap(text, room, size, bold=False):
    """Greedy word wrap into lines of at most `room` px; a longer word keeps its own line."""
    out = []
    for word in text.split():
        if out and width(f"{out[-1]} {word}", size, bold) <= room:
            out[-1] += f" {word}"
        else:
            out.append(word)
    return out or [""]


class Draw:
    def __init__(self, lay, scene):
        self.lay, self.th, self.scene, self.model = lay, lay.theme, scene, lay.model
        self.title_w = 0

    def child(self, cid):
        return self.model.groups[cid] if cid in self.model.groups else self.model.elements[cid]

    def descendants(self, g):
        out = []
        for m in g.members:
            out.append(m)
            if m in self.model.groups:
                out.extend(self.descendants(self.model.groups[m]))
        return out

    def span(self, u):
        return int(u.opts.get("span", 1))

    def style(self, u, base, shaded=False):
        if "highlight" in u.opts:
            return f"{base}-highlight"
        if "shade" in u.opts or (shaded and base == "stack-block"):
            return f"{base}-shade"
        return base

    def text(self, x, top, lines, owner, line, anchor="start", inside=None):
        """lines: (text, cls, size, bold) from `top` down; registers one label box."""
        th = self.th
        for i, (t, cls, _, _) in enumerate(lines):
            self.scene.add(sc.Text(x, top + th.font_size - 1 + i * th.line_height, t, f"t {cls}".strip(), anchor,
                                   line))
        tw = max(width(t, s, b) for t, _, s, b in lines)
        x0 = {"start": x, "middle": x - tw / 2, "end": x - tw}[anchor]
        self.scene.labels.append(sc.LabelBox(lbox(x0, top, tw, len(lines) * th.line_height),
                                             [t for t, *_ in lines], owner, line, inside))

    def labelled(self, u, room):
        """Bold first line and small further lines of a label, each wrapped to `room` px."""
        th, out = self.th, []
        for i, t in enumerate(u.label or ([] if anonymous(u) else [u.id])):
            size, bold = (th.font_size, True) if i == 0 else (th.small_size, False)
            cls = "b" if bold else "small" if u.kind == "block" else "small muted"
            out += [(s, cls, size, bold) for s in wrap(t, max(1, room), size, bold)]
        return out

    def set_title_width(self, layers, w):
        """One title column for all layers, so that their blocks start at the same x."""
        th, need = self.th, 0
        for g in layers:
            lines = g.label or ([] if anonymous(g) else [g.id])
            if not lines:
                continue
            need = max(need, max(width(s, th.font_size, True) for s in lines[0].split()))
        self.title_w = min(need, w * TITLE_CAP)

    def inner(self, u, w):
        """x offset and width of the content area of a container."""
        if u.kind == "layer" and self.title_w:
            off = PAD + self.title_w + GAP
            return off, w - off - PAD
        return PAD, w - 2 * PAD

    def head(self, u, w):
        """Header lines, a subtitle beside the title or None, and the height above the content of a
        group or aside."""
        th, room = self.th, w - 2 * PAD
        top = PAD + BLOCK_PAD if u.kind == "aside" else HEAD_TOP
        label = u.label or ([] if anonymous(u) else [u.id])
        if not label:
            return [], None, PAD
        beside = None
        if len(label) == 2 and (width(label[0], th.font_size, True) + 2 * th.min_space
                                + width(label[1], th.small_size) <= room):
            beside = [(label[1], "small muted", th.small_size, False)]
            lines = [(label[0], "b", th.font_size, True)]
        else:
            lines = self.labelled(u, room)
        return lines, beside, top + len(lines) * th.line_height + HEAD_BOT

    def rows_of(self, g):
        """Partition a container's members into rows of child nodes."""
        kids = [self.child(m) for m in g.members]
        cols = int(g.opts["cols"]) if "cols" in g.opts else None
        if g.kind == "aside":
            return [[self.child(m) for m in c.members] if c.kind == "row" else [c] for c in kids]
        rows, buf = [], []

        def flush():
            if cols is None:
                rows.append(list(buf))
            else:
                cur, used = [], 0
                for c in buf:
                    if cur and used + self.span(c) > cols:
                        rows.append(cur)
                        cur, used = [], 0
                    cur.append(c)
                    used += self.span(c)
                rows.append(cur)
            buf.clear()

        for c in kids:
            if c.kind == "row":
                if buf:
                    flush()
                rows.append([self.child(m) for m in c.members])
            else:
                buf.append(c)
        if buf:
            flush()
        return [r for r in rows if r]

    def row_widths(self, items, w):
        total = sum(self.span(c) for c in items)
        unit = (w - GAP * (total - 1)) / total
        return [self.span(c) * unit + (self.span(c) - 1) * GAP for c in items]

    def row_heights(self, rows, w):
        return [max(self.measure(c, cw) for c, cw in zip(row, self.row_widths(row, w))) for row in rows]

    def measure(self, u, w):
        th = self.th
        if u.kind == "block":
            return len(self.labelled(u, w - 2 * BLOCK_PAD)) * th.line_height + 2 * BLOCK_PAD
        off, iw = self.inner(u, w)
        rows = self.rows_of(u)
        content = sum(self.row_heights(rows, iw)) + GAP * (len(rows) - 1) if rows else 0
        if u.kind == "layer":
            title = len(self.labelled(u, self.title_w)) * th.line_height + 2 * BLOCK_PAD if self.title_w else 0
            return max(title, content) + 2 * PAD
        return self.head(u, w)[2] + content + PAD

    def draw_node(self, u, x, y, w, h, shaded=False):
        box = (x, y, x + w, y + h)
        if u.kind == "block":
            link = u.opts.get("detail")
            self.scene.add(sc.Rect(*box, self.style(u, "stack-block", shaded), RX_BLOCK, line=u.line))
            self.scene.elements.append(sc.Shape(u.id, u.kind, box, u.line, link=link))
            if link and w >= 60:
                self.scene.add(*detail_marker(box, line=u.line))
            self.text(x + BLOCK_PAD, y + BLOCK_PAD, self.labelled(u, w - 2 * BLOCK_PAD), u.id, u.line, inside=u.id)
            return
        base = "stack-group" if u.kind == "group" else "stack-layer"
        self.scene.add(sc.Rect(*box, self.style(u, base), RX_FRAME, line=u.line))
        self.scene.frames.append(sc.Frame(u.id, u.kind, box, u.line, self.descendants(u)))
        off, iw = self.inner(u, w)
        if u.kind == "layer":
            lines, top = self.labelled(u, self.title_w) if self.title_w else [], PAD
            if lines:
                self.text(x + PAD, y + PAD + BLOCK_PAD, lines, u.id, u.line)
        else:
            lines, beside, top = self.head(u, w)
            ty = y + (PAD + BLOCK_PAD if u.kind == "aside" else HEAD_TOP)
            if lines:
                self.text(x + PAD, ty, lines, u.id, u.line)
            if beside:
                self.text(x + w - PAD, ty, beside, u.id, u.line, "end")
        rows = self.rows_of(u)
        if not rows:
            return
        rhs = self.row_heights(rows, iw)
        extra = h - top - PAD - sum(rhs) - GAP * (len(rhs) - 1)
        if extra > 0 and u.kind != "aside":
            rhs = [rh + extra / len(rhs) for rh in rhs]
        shaded = shaded or "shade" in u.opts
        cy = y + top
        for row, rh in zip(rows, rhs):
            cx = x + off
            for c, cw in zip(row, self.row_widths(row, iw)):
                self.draw_node(c, cx, cy, cw, rh, shaded)
                cx += cw + GAP
            cy += rh + GAP


def build(model, dtype, theme, title="diagram"):
    if model.texts:
        raise MgramError("a stack diagram takes no 'text at'; write the text as a label", model.texts[0].line)
    lay = Layout(model, dtype, theme)
    parse(lay)
    semantics(lay)
    scene = sc.Scene(title, model.size, model.size_line)
    total_w = theme.sizes[model.size][0] - 2 * theme.pad
    d = Draw(lay, scene)
    left = next((a for a in lay.asides if "left" in a.opts), None)
    right = next((a for a in lay.asides if "left" not in a.opts), None)
    lw = round(total_w * int(left.opts.get("w", ASIDE_W)) / 100) if left else 0
    rw = round(total_w * int(right.opts.get("w", ASIDE_W)) / 100) if right else 0
    main_x = lw + LAYER_GAP if left else 0
    main_w = total_w - lw - rw - LAYER_GAP * len(lay.asides)
    d.set_title_width(lay.layers, main_w)

    layer_hs = [d.measure(g, main_w) for g in lay.layers]
    stack_h = sum(layer_hs) + LAYER_GAP * (len(layer_hs) - 1)
    aside_hs = [d.measure(a, aw) for a, aw in ((left, lw), (right, rw)) if a]
    total_h = max([stack_h, *aside_hs])
    layer_hs = [lh + (total_h - stack_h) / len(layer_hs) for lh in layer_hs]

    y = 0.0
    for g, lh in zip(lay.layers, layer_hs):
        d.draw_node(g, main_x, y, main_w, lh)
        y += lh + LAYER_GAP
    if left:
        d.draw_node(left, 0, 0, lw, total_h)
    if right:
        d.draw_node(right, total_w - rw, 0, rw, total_h)

    scene.extents.append((0, 0, total_w, total_h))
    lay.scene = scene
    return scene, lay


def issues(name):
    return lambda lay: lay.issues[name]


CHECKS = [
    Check("empty", "a layer, group, row or aside with no members", issues("empty")),
]

STYLE_FLAGS = {
    "highlight": "flag: draw in the highlight colours of the theme",
    "shade": "flag: fill with the surface tint for context",
}
SPAN_OPT = {"span": "column weight in its row (positive integer, default 1)"}
COLS_OPT = {"cols": "wrap children into rows of this many columns (positive integer)"}

ELEMENTS = [
    ElementKind("block", None, "A component box inside a layer, group, row or aside. Line 1 is bold, further "
                "lines are smaller and wrap to the block width.", "block",
                options={**STYLE_FLAGS, **SPAN_OPT}, anonymous=True, flags=tuple(STYLE_FLAGS)),
]

GROUPS = [
    GroupKind("layer", "a top-level horizontal band stacked from top to bottom; label is name and optional "
              "subtitle", anonymous=True, options={**STYLE_FLAGS, **COLS_OPT}, flags=tuple(STYLE_FLAGS)),
    GroupKind("group", "a titled sub-container nested inside a layer, group, row or aside", anonymous=True,
              options={**STYLE_FLAGS, **SPAN_OPT, **COLS_OPT}, flags=tuple(STYLE_FLAGS)),
    GroupKind("row", "an untitled horizontal row inside a layer, group or aside for explicit multi-row layouts",
              anonymous=True),
    GroupKind("aside", "a vertical cross-cutting band alongside the stack (right by default, or left); children "
              "stack top to bottom", anonymous=True,
              options={**STYLE_FLAGS, "left": "flag: place the aside on the left instead of the right",
                       "w": f"width share in percent (10..50, default {ASIDE_W})"},
              flags=(*STYLE_FLAGS, "left")),
]

STYLES = {
    "stack-layer": "fill:{surface};stroke:{line};stroke-width:1.2",
    "stack-layer-highlight": "fill:{highlight-fill};stroke:{highlight};stroke-width:2",
    "stack-layer-shade": "fill:{bg};stroke:{line};stroke-width:1.2;stroke-dasharray:5 3",
    "stack-group": "fill:none;stroke:{line};stroke-width:1",
    "stack-group-highlight": "fill:{highlight-fill};stroke:{highlight};stroke-width:1.5",
    "stack-group-shade": "fill:{surface};stroke:{line};stroke-width:1;stroke-dasharray:4 3",
    "stack-block": "fill:{bg};stroke:{line};stroke-width:1",
    "stack-block-highlight": "fill:{highlight-fill};stroke:{highlight};stroke-width:1.5",
    "stack-block-shade": "fill:{surface};stroke:{line};stroke-width:1",
}

SYNTAX = """\
layer [<id>] [highlight|shade] [cols=N] [: name [| subtitle]] {  ...  }
group [<id>] [highlight|shade] [span=N] [cols=N] [: name [| subtitle]] {  ...  }
row {  ... blocks or groups ...  }
aside [<id>] [left] [highlight|shade] [w=N] [: name [| subtitle]] {  ...  }
block [<id>] [highlight|shade] [span=N] [detail=FILE] [: name | detail ...]
Layers stack top to bottom in source order; asides span the full stack height."""

EXAMPLE = """\
stack
size medium
layer : Interfaces {
  block : Web UI | browser, HTMX
  block : REST API | /api/v1/
}
layer highlight : Application {
  group span=2 : Core Services {
    block : Ingest | validation
    block : Domain | state, jobs
  }
  block : Workers | async queue
}
layer shade : Infrastructure {
  block : Database | PostgreSQL
  block : Broker | Valkey
}
aside shade : Operations {
  block : Deploy | Compose, Ansible
  block : Logs | VictoriaLogs
}
"""

DOC = """\
Architecture stack diagrams: layers of component cards, nested groups and
cross-cutting side bands. Use stack for whole-project or subsystem overviews
where structure and containment matter more than point-to-point arrows (for
dependencies use component; for execution contexts and concurrency seams use
layers). There is no `at` and no placer: layers stack top to bottom in source
order, and children inside a layer or group sit side by side. Layer names
share one title column on the left, so the contents of all layers start at
the same x and no layer spends a header row on its name.

Use `cols=N` on a layer or group to wrap children into a grid, `row { ... }`
for asymmetric rows, and `span=N` on a block or group to give it more column
weight. An `aside` stands vertically beside the stack (right by default, or
`left`) and stretches to match its height. Every block supports `detail=` to
link to a deeper diagram in Sphinx HTML.

Size: layers fill the width of the size setting (minus any aside). `size
medium` fits 4-5 layers comfortably; `size large` fits wider grids and an
aside."""

TYPE = DiagramType("stack", DOC, ELEMENTS, [], GROUPS, CHECKS, build=build, example=EXAMPLE, syntax=SYNTAX,
                   flags={}, palette={}, styles=STYLES, element_options={}, connection_options={})
