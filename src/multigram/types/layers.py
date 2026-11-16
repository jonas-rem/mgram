"""Layer diagrams: execution contexts as bands of cells, and the seams that hand work from one to the next."""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import scene as sc
from ..dsl import MultigramError, anonymous
from ..geometry import lbox
from ..grid import detail_marker
from ..registry import Check, DiagramType, ElementKind, GroupKind
from ..text import width

PAD, GAP, PIPE_GAP = 12, 12, 28  # px: inside a layer, between cells, between the cells of a pipeline
CELL_PAD, LAYER_GAP, SEAM_H = 8, 10, 34  # px: text inset of a cell, between two layers, height of a seam
HEAD = 8  # px of an arrow head
WARN = "!"  # a cell line that starts with it is drawn as a violation


@dataclass
class Layout:
    """What the layers build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    units: list = field(default_factory=list)  # layers (dsl.Group) and seams (dsl.Element) from top to bottom
    issues: dict = field(default_factory=lambda: {"rule": [], "seam": []})
    scene: sc.Scene | None = None


def name(u):
    return u.label[0] if u.label else u.kind if anonymous(u) else u.id


def parse(lay):
    model = lay.model
    for g in model.groups.values():
        if g.id in FLAGS:  # `layer highlight : ...` without an id
            g.opts[g.id] = True
        if g.parent:
            raise MultigramError("a layer holds cells, not another layer", g.line)
        for o, v in g.opts.items():
            if v is not True:
                raise MultigramError(f"{o} is a flag: write '{o}' without a value", g.line)
        if "highlight" in g.opts and "shade" in g.opts:
            raise MultigramError("a layer is highlight or shade, not both", g.line)
    for e in model.elements.values():
        if e.kind == "cell" and not e.group:
            raise MultigramError("a cell belongs inside a layer: 'layer : Name | rule {' ... '}'", e.line)
        if e.kind == "seam" and e.group:
            raise MultigramError("a seam stands between two layers, not inside one", e.line)
    lay.units = sorted([*model.groups.values(), *(e for e in model.elements.values() if e.kind == "seam")],
                       key=lambda u: u.line)
    if not model.groups:
        raise MultigramError("a layers diagram needs a layer: 'layer : Name | rule {' ... '}'", 1)


def semantics(lay):
    for g in (u for u in lay.units if u.kind == "layer"):
        if len(g.label) < 2:
            lay.issues["rule"].append((g.line, f"layer {name(g)} states no rule",
                                       "add it as second label line, e.g. 'layer : Name | blocking forbidden {'"))
    kinds = [u.kind for u in lay.units]
    for k, u in enumerate(lay.units):
        if u.kind == "seam" and not (0 < k < len(kinds) - 1 and kinds[k - 1] == kinds[k + 1] == "layer"):
            lay.issues["seam"].append((u.line, f"seam {name(u)} does not stand between two layers",
                                       "move it between the layers whose hand-over it names"))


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
    def __init__(self, lay, scene, w):
        self.lay, self.th, self.scene, self.w = lay, lay.theme, scene, w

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

    def seam(self, e, y):
        th, w = self.th, self.w
        parts = e.label or ([] if anonymous(e) else [e.id])
        sep, cy = " · ", y + SEAM_H / 2
        widths = [width(p, th.font_size, i == 0) for i, p in enumerate(parts)]
        tw = sum(widths) + width(sep, th.font_size) * max(0, len(parts) - 1)
        x = (w - tw) / 2
        ends = [(0, x - 8), (x + tw + 8, w)] if parts else [(0, w)]
        self.scene.add(*(sc.Polyline([(a, cy), (b, cy)], "seam", e.line) for a, b in ends if b - a > 1))
        if parts:
            top = cy - th.line_height / 2
            base = top + th.font_size - 1
            for i, (p, pw) in enumerate(zip(parts, widths)):
                if i:
                    sw = width(sep, th.font_size)
                    self.scene.add(sc.Text(x + sw / 2, base, sep.strip(), "t muted", "middle", e.line))
                    x += sw
                self.scene.add(sc.Text(x, base, p, "t b" if i == 0 else "t", "start", e.line))
                x += pw
            self.scene.labels.append(sc.LabelBox(lbox((w - tw) / 2, top, tw, th.line_height), parts, e.id, e.line))
        return y + SEAM_H

    def cell_lines(self, e, room):
        th, out = self.th, []
        for i, t in enumerate(e.label or [e.id]):
            warn = t.startswith(WARN)
            t = t[1:].strip() if warn else t
            size, bold = (th.font_size, True) if i == 0 else (th.small_size, False)
            cls = " ".join(filter(None, ["b" if bold else "small", "warn" if warn else ""]))
            out += [(s, cls, size, bold) for s in wrap(t, room, size, bold)]
        return out

    def layer(self, g, y):
        th, w, model = self.th, self.w, self.lay.model
        lines = g.label or ([] if anonymous(g) else [g.id])
        title, rules = lines[:1], lines[1:]
        tw = max((width(t, th.font_size, True) for t in title), default=0)
        rw = max((width(t, th.small_size) for t in rules), default=0)
        below = bool(rules) and tw + 2 * th.min_space + rw > w - 2 * PAD - 4
        head = 10 + th.line_height * (len(title) + len(rules) if below else max(len(title), len(rules), 1)) + 10
        cells = [model.elements[m] for m in g.members]
        n, gap = len(cells), PIPE_GAP if "pipe" in g.opts else GAP
        cw = (w - 2 * PAD - gap * (n - 1)) / n if n else 0
        texts = [self.cell_lines(e, cw - 2 * CELL_PAD) for e in cells]
        ch = max((len(t) * th.line_height + 2 * CELL_PAD for t in texts), default=0)
        h = head + (ch + PAD if cells else 0)
        style = "layer-highlight" if "highlight" in g.opts else "layer-shade" if "shade" in g.opts else "layer"
        self.scene.add(sc.Rect(0, y, w, y + h, style, 8, line=g.line))
        self.scene.frames.append(sc.Frame(g.id, g.kind, (0, y, w, y + h), g.line, list(g.members)))
        if title:
            self.text(PAD + 2, y + 10, [(title[0], "b", th.font_size, True)], g.id, g.line)
        if rules:
            r = [(t, "small muted", th.small_size, False) for t in rules]
            if below:
                self.text(PAD + 2, y + 10 + th.line_height * len(title), r, g.id, g.line)
            else:
                self.text(w - PAD - 2, y + 10, r, g.id, g.line, "end")
        cy = y + head + ch / 2
        for k, (e, t) in enumerate(zip(cells, texts)):
            x = PAD + k * (cw + gap)
            box = (x, y + head, x + cw, y + head + ch)
            link = e.opts.get("detail")
            self.scene.add(sc.Rect(*box, "cell", 5, line=e.line))
            self.scene.elements.append(sc.Shape(e.id, e.kind, box, e.line, link=link))
            if link and cw >= 60:
                self.scene.add(*detail_marker(box))
            self.text(x + CELL_PAD, y + head + CELL_PAD, t, e.id, e.line, inside=e.id)
            if "pipe" in g.opts and k < n - 1:
                x0, x1 = x + cw + 3, x + cw + gap - 3
                self.scene.add(sc.Polyline([(x0, cy), (x1 - HEAD, cy)], "ln", g.line),
                               sc.Polygon([(x1, cy), (x1 - HEAD, cy - 4), (x1 - HEAD, cy + 4)], "arrow", g.line))
        return y + h


def build(model, dtype, theme, title="diagram"):
    if model.texts:
        raise MultigramError("a layers diagram takes no 'text at'; write the text as a label",
                             model.texts[0].line)
    lay = Layout(model, dtype, theme)
    parse(lay)
    semantics(lay)
    scene = sc.Scene(title, model.size, model.size_line)
    w = theme.sizes[model.size][0] - 2 * theme.pad
    d, y, prev = Draw(lay, scene, w), 0.0, None
    for u in lay.units:
        if prev == u.kind == "layer":
            y += LAYER_GAP
        y = d.seam(u, y) if u.kind == "seam" else d.layer(u, y)
        prev = u.kind
    scene.extents.append((0, 0, w, y))
    lay.scene = scene
    return scene, lay


def issues(name):
    return lambda lay: lay.issues[name]


CHECKS = [
    Check("rule", "a layer without a rule, its second label line, e.g. blocking forbidden", issues("rule")),
    Check("seam", "a seam that does not stand between two layers", issues("seam")),
]

ELEMENTS = [
    ElementKind("cell", None, "A part that runs in its layer: an ISR, a work item, a thread, a handler. The "
                "label is its name and lines of detail, wrapped to the cell width; a line that starts with ! "
                "is a violation, e.g. a call that blocks where the layer forbids it, drawn in red.", "cell",
                anonymous=True),
    ElementKind("seam", None, "The hand-over between the layers above and below it, drawn as a dashed line "
                "across the diagram: name | mechanism | note, e.g. Queue seam | k_work_submit() ↓.", "seam",
                anonymous=True),
]

FLAGS = {"highlight": "flag: the layer the diagram is about, in the highlight colours",
         "shade": "flag: a layer of context, filled grey",
         "pipe": "flag: the cells form a pipeline, with an arrow from each to the next"}

GROUPS = [GroupKind("layer", "an execution context with its cells side by side; the label is its name and "
                    "its rule, e.g. Work queue | blocking allowed", anonymous=True, options=FLAGS)]

PALETTE = dict(warn="#C62828")

STYLES = {
    "layer": "fill:{bg};stroke:{line};stroke-width:1.2",
    "layer-highlight": "fill:{highlight-fill};stroke:{highlight};stroke-width:2",
    "layer-shade": "fill:{surface};stroke:{line};stroke-width:1.2",
    "cell": "fill:{bg};stroke:{line};stroke-width:1",
    "seam": "fill:none;stroke:{muted};stroke-width:1.2;stroke-dasharray:6 4",
    "warn": "fill:{warn}",
}

SYNTAX = """\
layer [<id>] [highlight|shade] [pipe] [: name | rule] {     ... cells ...     }
cell [<id>] [: name | detail | !violation]          inside a layer, side by side
seam [<id>] [: name | mechanism | note]             between two layers
Layers and seams follow each other from top to bottom in source order."""

EXAMPLE = """\
layers
# Sensor node: where code may block
layer : Interrupts | blocking forbidden {
  cell : GPIO ISR | data-ready pin, gives the semaphore
  cell : Radio ISR | !logs over UART
}
seam : Semaphore seam | k_sem_give() ↓
layer highlight pipe : Sensor thread | blocking allowed, priority 5 {
  cell : Read | i2c_burst_read()
  cell : Filter | median of 5
  cell : Queue | k_msgq_put() · K_NO_WAIT
}
seam : Queue seam | k_msgq_get() ↓
layer shade : BLE host thread | blocking allowed {
  cell : Notify | bt_gatt_notify()
}
"""

DOC = """\
Layer diagrams of execution contexts: interrupts, work queues, threads, the
application. Each layer is a band of the full width with its name and its
rule at the top, e.g. blocking forbidden, and its cells side by side, of
equal width. A seam between two layers names the mechanism that hands work
from one to the next, e.g. a work queue submit or a FIFO. There is no `at`
and no placer: layers and seams follow the source order from top to bottom.

A cell text wraps to the cell width; its first line is bold. A line that
starts with ! marks a violation, e.g. a call that blocks in a layer that
forbids it, and is drawn in red. The flag pipe on a layer draws an arrow from
each cell to the next. highlight marks the layer the diagram is about, shade a
layer of context.

Size: the layers fill the width of the size setting. A layer with one line
of cell text takes about 80 px, a seam 34 px, so size medium holds about 5
layers with seams."""

TYPE = DiagramType("layers", DOC, ELEMENTS, [], GROUPS, CHECKS, build=build, example=EXAMPLE, syntax=SYNTAX,
                   flags={}, palette=PALETTE, styles=STYLES, element_options={}, connection_options={})
