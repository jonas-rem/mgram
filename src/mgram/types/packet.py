# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Packet and register layouts: fields of a width in bits, wrapped into rows of a fixed width."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .. import scene as sc
from ..dsl import MgramError, anonymous
from ..geometry import inset, lbox
from ..grid import detail_marker
from ..registry import HIGHLIGHT, Check, DiagramType, ElementKind, GroupKind, highlight
from ..text import width

ROW, MAX_ROW, MAX_CELL = 36, 72, 48  # px: row height, its limit for turned texts, cell width limit
ZIG, BRACKET = 4, 6  # px: depth of the zig-zag and of a section bracket
STEPS = (1, 2, 4, 8, 16, 32)


@dataclass
class Seg:
    box: tuple
    row: int
    b0: int
    b1: int
    open0: bool  # continues from the row before
    open1: bool  # continues in the next row


@dataclass
class Field:
    el: object
    bits: int | None  # None: variable length
    section: object | None
    segs: list = field(default_factory=list)

    @property
    def name(self):
        return self.el.label[0] if self.el.label else self.el.kind if anonymous(self.el) else self.el.id

    @property
    def lines(self):
        return self.el.label or ([] if anonymous(self.el) or self.el.kind == "reserved" else [self.el.id])


@dataclass
class Layout:
    """What the packet build knows; semantic checks read it."""
    model: object
    dtype: object
    theme: object
    width: int = 32
    step: int = 1
    offsets: str = "bytes"
    fields: list = field(default_factory=list)
    rows: list = field(default_factory=list)  # offset in bits of each row, None after a variable field
    cell: float = 20
    row_h: float = ROW
    issues: dict = field(default_factory=lambda: {"field-text": [], "length": []})
    scene: sc.Scene | None = None

    def y(self, row):
        return row * self.row_h


def count(v, what, line):
    if v is True or not str(v).lstrip("-").isdigit():
        raise MgramError(f"{what}= takes a whole number, e.g. {what}=8", line)
    if int(v) <= 0:
        raise MgramError(f"{what}={v}: must be positive", line)
    return int(v)


def parse(lay):
    model = lay.model
    rulers = [e for e in model.elements.values() if e.kind == "ruler"]
    if len(rulers) > 1:
        raise MgramError(f"one ruler per diagram; the first is in line {rulers[0].line}", rulers[1].line)
    if rulers:
        r = rulers[0]
        if r.group:
            raise MgramError("write the ruler outside sections", r.line)
        lay.width = count(r.opts.get("width", 32), "width", r.line)
        if "step" in r.opts:
            lay.step = count(r.opts["step"], "step", r.line)
        lay.offsets = r.opts.get("offsets", "bytes" if lay.width % 8 == 0 else "bits")
        if lay.offsets not in ("bytes", "bits", "none"):
            raise MgramError(f"offsets={lay.offsets}: expected bytes, bits or none", r.line)
        if lay.offsets == "bytes" and lay.width % 8:
            raise MgramError(f"offsets=bytes needs a width that is a multiple of 8, not {lay.width}; write "
                                 "offsets=bits", r.line)
    for g in model.groups.values():
        if g.parent:
            raise MgramError("a section holds fields, not another section", g.line)
    for e in sorted(model.elements.values(), key=lambda e: e.line):
        if e.kind == "ruler":
            continue
        o, n = e.opts, None
        if "var" in o and o["var"] is not True:
            raise MgramError("var is a flag: write 'var' without a value", e.line)
        if sum(k in o for k in ("bits", "bytes", "var")) != 1:
            raise MgramError(f"{e.kind} needs one of bits=<n>, bytes=<n> or var", e.line)
        if "bits" in o:
            n = count(o["bits"], "bits", e.line)
        elif "bytes" in o:
            n = 8 * count(o["bytes"], "bytes", e.line)
        lay.fields.append(Field(e, n, model.groups.get(e.group)))
    if not lay.fields:
        raise MgramError("a packet needs a field: 'field <id> bits=16 : name'", 1)
    for g in model.groups.values():
        if not any(f.section is g for f in lay.fields):
            raise MgramError("a section needs a field", g.line)


def wrap(lay):
    """Segments in rows of `width` bits; a variable field takes the rest of its row."""
    w, row, col, total, known = lay.width, 0, 0, 0, True

    def seg(f, b0, b1, open0, open1):
        if b0 == 0:
            lay.rows.append(total if known else None)
        f.segs.append(Seg((), row, b0, b1, open0, open1))

    for f in lay.fields:
        if f.bits is None:
            seg(f, col, w, False, False)
            row, col, known = row + 1, 0, False
            continue
        left = f.bits
        while left:
            n = min(left, w - col)
            seg(f, col, col + n, left < f.bits, n < left)
            col, left, total = col + n, left - n, total + n
            if col == w:
                row, col = row + 1, 0


def lengths(lay):
    reg = "msb" in lay.model.flags and all(f.bits for f in lay.fields)
    need, run, last = lay.width if reg else 8, 0, None
    for f in lay.fields + [None]:
        if f is not None and f.bits is not None:
            run, last = run + f.bits, f
            continue
        if last and run % need:
            what = "the register has" if reg else f"the fields before {f.name} take" if f else "the packet has"
            lay.issues["length"].append((last.el.line, f"{what} {run} bits, not a multiple of {need}",
                                         f"add 'reserved bits={need - run % need}' after {last.name}, or correct "
                                         "a width"))
        run, last = 0, None


def texts(lay):
    """Per field: the segment, lines and whether the text is turned by 90 degrees."""
    th, out = lay.theme, {}
    for f in lay.fields:
        lines = f.lines
        if not lines:
            continue
        wide = [s for s in f.segs if s.b1 - s.b0 == max(t.b1 - t.b0 for t in f.segs)]
        s = wide[(len(wide) - 1) // 2]
        sw = (s.b1 - s.b0) * lay.cell
        tw = max(width(t, th.font_size if i == 0 else th.small_size) for i, t in enumerate(lines))
        th_ = len(lines) * th.line_height
        if tw + 6 <= sw and th_ + 4 <= MAX_ROW:
            out[f.el.id] = (s, lines, False)
            lay.row_h = max(lay.row_h, th_ + 4)
        elif th_ + 2 <= sw and tw + 8 <= MAX_ROW:
            out[f.el.id] = (s, lines, True)
            lay.row_h = max(lay.row_h, tw + 8)
        else:
            out[f.el.id] = (s, lines, False)
            room = f"{MAX_ROW - 8} px turned by 90°" if th_ + 2 <= sw else f"{sw - 6:.0f} px"
            who = f.el.kind + ("" if anonymous(f.el) else f" {f.el.id}")
            lay.issues["field-text"].append((f.el.line, f"the text '{' '.join(lines)}' of {who} needs {tw:.0f} px, "
                                             f"its cell has {room}", "abbreviate the text, or give the rows "
                                             f"fewer bits with 'ruler width={max(8, lay.width // 2)}' or a larger "
                                             "size"))
    return out


def hatch(box, gap=6):
    x0, y0, x1, y1 = box
    h, out, c = y1 - y0, [], x0 - (y1 - y0)
    while c < x1:
        p, q = (c, y1), (c + h, y0)
        if p[0] < x0:
            p = (x0, y1 - (x0 - p[0]))
        if q[0] > x1:
            q = (x1, y0 + (q[0] - x1))
        if p[0] < q[0]:
            out.append(sc.Polyline([p, q], "hatch"))
        c += gap
    return out


def zigzag(x, y0, y1):
    n = max(2, round((y1 - y0) / 8))
    return sc.Polyline([(x + (ZIG / 2 if k % 2 else -ZIG / 2) * (0 < k < 2 * n), y0 + k * (y1 - y0) / (2 * n))
                        for k in range(2 * n + 1)], "edge")


def label(scene, lay, lines, cx, cy, owner, line, cls="", turned=False, anchor="middle", inside=None, halo=False):
    th = lay.theme
    h = len(lines) * th.line_height
    tw = max(width(t, th.small_size if "small" in cls or i else th.font_size) for i, t in enumerate(lines))
    items = [sc.Text(0, -h / 2 + th.font_size - 1 + i * th.line_height, t,
                     " ".join(filter(None, ["t", cls, "small muted" if i else "", hl])), anchor, line)
             for hl in (["halo", ""] if halo else [""]) for i, t in enumerate(lines)]
    if turned:
        scene.add(sc.Group(items, cx, cy, 270, line=line))
        box = lbox(cx - h / 2, cy - tw / 2, h, tw)
    else:
        scene.add(*(sc.Text(cx, cy + t.y, t.text, t.cls, anchor, line) for t in items))
        box = lbox(cx - {"middle": tw / 2, "start": 0, "end": tw}[anchor], cy - h / 2, tw, h)
    if inside:
        c = inset(next(e.box for e in scene.elements if e.id == inside), 2)
        box = (max(box[0], c[0]), max(box[1], c[1]), min(box[2], c[2]), min(box[3], c[3]))
    scene.labels.append(sc.LabelBox(box, lines, owner, line, inside))


def build(model, dtype, theme, title="diagram"):
    if model.texts:
        raise MgramError("a packet diagram takes no 'text at'; write the text as a field label or section "
                             "title", model.texts[0].line)
    lay = Layout(model, dtype, theme)
    parse(lay)
    wrap(lay)
    lengths(lay)
    w, sm, lh, msb = lay.width, theme.small_size, theme.line_height, "msb" in model.flags
    offs = [None if o is None else str(o // 8 if lay.offsets == "bytes" else o) for o in lay.rows]
    off_w = 0 if lay.offsets == "none" else max([width(o, sm) for o in offs if o] + [0]) + 8
    sections = list(model.groups.values())
    sec_w = max([width(t, theme.font_size) for g in sections for t in g.label] + [0]) + BRACKET + 14 \
        if sections else 0
    avail = theme.sizes[model.size][0] - 2 * theme.pad - 2 - off_w - sec_w - ZIG
    lay.cell = max(4, min(MAX_CELL, math.floor(avail / w)))
    cell, placed = lay.cell, texts(lay)
    rh, scene = lay.row_h, sc.Scene(title, model.size, model.size_line)
    for f in lay.fields:
        for s in f.segs:
            s.box = (s.b0 * cell, lay.y(s.row), s.b1 * cell, lay.y(s.row) + rh)
    edges, cuts, zigs = [], [], []
    for f in lay.fields:
        res = f.el.kind == "reserved"
        for k, s in enumerate(f.segs):
            scene.add(sc.Rect(*s.box, "cell-res" if res else highlight("cell", f.el.opts), line=f.el.line))
            if res:
                scene.add(*hatch(s.box))
            x0, y0, x1, y1 = s.box
            for y, o in ((y0, f.segs[k - 1] if s.open0 else None), (y1, f.segs[k + 1] if s.open1 else None)):
                h0, h1 = (max(s.b0, o.b0) * cell, min(s.b1, o.b1) * cell) if o else (x1, x1)
                edges += [[(x0, y), (max(x0, h0), y)], [(min(x1, h1), y), (x1, y)]]
                if o and y == y0 and h0 < h1:
                    cuts.append([(h0, y), (h1, y)])
            for x, open_, end in ((x0, s.open0, s.b0 == 0), (x1, s.open1, s.b1 == w)):
                if f.bits is None and end:
                    zigs.append((x, y0, y1))
                elif open_:
                    cuts.append([(x, y0), (x, y1)])
                else:
                    edges.append([(x, y0), (x, y1)])
            link = f.el.opts.get("detail")
            scene.elements.append(sc.Shape(f.el.id + (f" #{k + 1}" if k else ""), f.el.kind, s.box, f.el.line, link=link))
            if link and not k and x1 - x0 >= 60:
                scene.add(*detail_marker(s.box, line=f.el.line))
    edges = sorted({tuple(e) for e in edges if tuple(e[0]) != tuple(e[1])})
    scene.add(*(sc.Polyline(list(e), "cut") for e in cuts), *(sc.Polyline(list(e), "edge") for e in edges),
              *(zigzag(*z) for z in zigs))
    for f in lay.fields:
        if f.el.id in placed:
            s, lines, turned = placed[f.el.id]
            k, res = f.segs.index(s), f.el.kind == "reserved"
            sid = f.el.id + (f" #{k + 1}" if k else "")
            label(scene, lay, lines, (s.box[0] + s.box[2]) / 2, (s.box[1] + s.box[3]) / 2, sid, f.el.line,
                  "muted" if res else "", turned, inside=sid, halo=res)
    step = lay.step if lay.step > 1 else next(
        (k for k in STEPS if k * cell >= width(str(w - 1), sm) + 4), w)
    scene.add(*(sc.Polyline([(b * cell, 0), (b * cell, -(6 if (w - b if msb else b) % 8 == 0 else 3))], "tick")
                for b in range(w + 1)))
    for b in range(w):
        n = w - 1 - b if msb else b
        if n % step == 0:
            label(scene, lay, [str(n)], (b + 0.5) * cell, -8 - lh / 2, "ruler", 1, "muted small")
    for r, o in enumerate(offs):
        if o is not None and lay.offsets != "none":
            label(scene, lay, [o], -8, lay.y(r) + rh / 2, "offset", 1, "muted small", anchor="end")
    for g in sections:
        segs = [s for f in lay.fields if f.section is g for s in f.segs]
        first, last = segs[0], segs[-1]
        end = w if last is lay.fields[-1].segs[-1] else last.b1
        y0, y1 = lay.y(first.row) + rh * first.b0 / w + 2, lay.y(last.row) + rh * end / w - 2
        x = w * cell + ZIG + 4
        scene.add(sc.Polyline([(x, y0), (x + BRACKET, y0), (x + BRACKET, y1), (x, y1)], "bracket", g.line))
        if g.label:
            label(scene, lay, g.label, x + BRACKET + 8, (y0 + y1) / 2, g.id, g.line, anchor="start")
    scene.extents.append((-ZIG, -6, w * cell + ZIG, lay.y(len(lay.rows))))
    lay.scene = scene
    return scene, lay


def issues(name):
    return lambda lay: lay.issues[name]


CHECKS = [
    Check("field-text", "a field text that fits its cell neither across nor turned by 90°", issues("field-text")),
    Check("length", "fixed fields that do not end at a byte boundary before a variable field or at the end; "
          "with msb and no variable field, that do not fill the last row", issues("length")),
]

SIZE = {"bits": "width in bits", "bytes": "width in bytes, instead of bits=",
        "var": "variable length: the field takes the rest of its row; the offsets after it are unknown"}

ELEMENTS = [
    ElementKind("ruler", None, "The bit ruler above the first row, at most one: width= bits per row (default "
                "32), step= between bit numbers (default: every bit whose number fits), offsets= at the left "
                "of each row (default bytes, or bits if the width is not a multiple of 8).", "ruler",
                {"width": "bits per row, default 32", "step": "show every n-th bit number",
                 "offsets": "bytes, bits or none"}, anonymous=True),
    ElementKind("field", None, "A field; the label is its name and an optional second line, e.g. the size or a "
                "value. A field that crosses the end of a row continues in the next one. A text that does not "
                "fit across a narrow cell is turned by 90°.", "field", {**SIZE, **HIGHLIGHT}, anonymous=True,
                flags=("var",)),
    ElementKind("reserved", None, "A reserved or padding field, hatched; the label is optional.", "reserved",
                SIZE, anonymous=True, flags=("var",)),
]

GROUPS = [GroupKind("section", "fields under a title, marked by a bracket at the right; the label is the "
                    "title", anonymous=True)]

STYLES = {
    "cell": "fill:{surface};stroke:none",
    "cell-res": "fill:{bg};stroke:none",
    "hatch": "fill:none;stroke:{line};stroke-width:0.8",
    "edge": "fill:none;stroke:{fg};stroke-width:1.2;stroke-linejoin:round",
    "cut": "fill:none;stroke:{fg};stroke-width:1.2;stroke-dasharray:3 3",
    "tick": "fill:none;stroke:{muted};stroke-width:1",
    "bracket": "fill:none;stroke:{muted};stroke-width:1.2",
}

SYNTAX = """\
ruler [width=<bits>] [step=<n>] [offsets=bytes|bits|none]    optional, at most one
field [<id>] bits=<n>|bytes=<n>|var [: name | second line]
reserved [<id>] bits=<n>|bytes=<n>|var [: label]               hatched
section [<id>] [: title] {     ... fields ...     }
Fields follow each other in source order, left to right, wrapped into rows of width= bits."""

EXAMPLE = """\
packet
# A sensor record in flash: header, samples and a CRC
section : Header {
  field magic bytes=2 : Magic | 0xA55A
  field ver bits=4 : Version
  field type bits=4 : Type
  field valid bits=1 : V
  field err bits=1 : E
  reserved bits=6 : Reserved
  field ts bytes=6 : Timestamp | ms since boot
  field len bytes=2 : Length
}
section : Body {
  field data var : Samples | Length bytes
  field crc bytes=4 : CRC-32
}
"""

DOC = """\
Packet and register layouts in the style of the RFC header figures: fields of
a width in bits, in source order from left to right, wrapped into rows of 32
bits (ruler width= changes it). There is no `at` and no placer. A field that
crosses the end of a row continues in the next one; dashed sides mark the
break. A bit ruler numbers the bits above the first row, from 0 at the left or,
with the flag msb, from width-1 down to 0 as in register layouts; the byte
offset of each row stands at its left.

A variable field (var), such as options or a payload, takes the rest of its
row and has zig-zag sides; the offsets after it are unknown and not shown. A
text that does not fit across a narrow cell, such as a 1-bit flag, is turned
by 90°; the rows grow up to 72 px for it. Reserved fields are hatched. A
section marks fields with a bracket and a title at the right.

Size: the rows fill the width of the size setting, at most 48 px per bit;
with size medium and 32 bits a bit is about 20 px. A row takes 36 px, so size
medium holds about 13 rows."""

TYPE = DiagramType("packet", DOC, ELEMENTS, [], GROUPS, CHECKS, build=build, example=EXAMPLE, syntax=SYNTAX,
                   flags={"msb": "number the bits from width-1 at the left down to 0, as in register layouts"},
                   styles=STYLES, element_options={}, connection_options={})
