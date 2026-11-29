# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Hardware block diagrams: ICs and modules in packages and on boards, joined by buses, signals and power."""
from __future__ import annotations

from dataclasses import replace

from ..labels import Block
from ..place import layered
from ..registry import HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind, Symbol, half_size
from ..scene import Rect
from ..theme import ROUND, line_styles
from . import uml


def box(cls, w, h):
    def make(o, g):
        hw, hh = half_size(o, w, h, g)
        return Symbol([Rect(-hw, -hh, hw, hh, cls, 3)], {}, (-hw, -hh, hw, hh))
    return make


TAGS = "~tags"  # (kind of the line, text) per line drawn as a tag in this element


def content(el):
    lines, tags = el.label or [el.id], el.opts.get(TAGS, [])
    return [[Block(lines[:1], "b")] + ([Block(lines[1:], "small")] if lines[1:] else [])
            + [Block([" · ".join(t for k, t in tags if k == kind)], f"small b tag-{kind}")
               for kind in dict.fromkeys(k for k, _ in tags)]]


def bar_content(el):
    return [[Block([" · ".join(el.label or [el.id])], "small b")]]


BAR = ("Without w (h in a horizontal flow) it is as long as the elements on its fuller side stand side by "
       "side; the label sits inside, its lines joined by ·.")
TAG_OPT = {"tags": "draw each line from it to a block or source as a tag inside that element, e.g. 1V8, "
                   "instead of a line"}

ELEMENTS = [
    ElementKind("block", box("sym-s", 5, 2.5), "Block: an IC, a module or a part, e.g. a CPU core, a sensor or "
                "a driver; line 1 is the name, further lines are smaller, e.g. the part number.",
                options=HIGHLIGHT, auto_ports=True, content=content),
    ElementKind("source", box("source", 5, 2.5), "Power source: a battery, a supply input or a harvester; "
                "drawn in the power colour.", options=HIGHLIGHT, auto_ports=True, content=content),
    ElementKind("bus", box("bus", 4, 1), f"Bus: a bar that a controller and its devices share, e.g. I2C, "
                f"SPI or CAN. {BAR}", options=TAG_OPT, auto_ports=True, content=bar_content, pad=10, pad_y=2,
                span=True),
    ElementKind("rail", box("rail", 4, 1), f"Power rail: a bar that one supply feeds and several parts take "
                f"power from. {BAR}", options=TAG_OPT, auto_ports=True, content=bar_content, pad=10, pad_y=2,
                span=True),
    uml.NOTE,
]

CONNECTIONS = uml.named([
    ConnectionKind("link", "a and b exchange data, e.g. over a bus or a memory interface: solid line; the "
                   "label names it", label_on_line=True),
    ConnectionKind("signal", "a drives b, e.g. a GPIO, an interrupt or PWM: arrow at b", head="arrow",
                   label_on_line=True),
    ConnectionKind("power", "a supplies b: thick line in the power colour, arrow at b; the label names "
                   "the voltage", head="arrow", label_on_line=True),
    uml.ATTACH,
])

GROUPS = [
    GroupKind("package", "a SiP, SoC or module that holds its members: a solid frame", "package"),
    GroupKind("board", "a PCB, a device or a power domain: a dashed frame", "board"),
]


# ---------------------------------------------------------------- semantic checks

def lines_at(layout, p):
    return [r for r in layout.connections for part in (r.parts or [r]) if p in (part.a.el, part.b.el)]


def tagged(layout, p):
    """Number of tags from p and in p."""
    return sum(e.el.opts.get("~from", []).count(p.id) for e in layout.elements.values()) + \
        len(p.el.opts.get(TAGS, []))


def check_unconnected(layout):
    for p in layout.elements.values():
        if p.kind.name != "note" and not lines_at(layout, p) and not tagged(layout, p):
            yield p.line, f"{p.kind.name} {p.id} has no line", f"connect {p.id} or remove it"


def check_bar(layout):
    for p in layout.elements.values():
        if p.kind.name not in ("bus", "rail"):
            continue
        rs = lines_at(layout, p)
        want = "power" if p.kind.name == "rail" else "link"
        bad = [r for r in rs if r.kind != want]
        if bad:
            yield bad[0].line, f"{bad[0].name}: a {p.kind.name} takes {want} lines", \
                f"write {want}" + (" or attach a signal to the part, not the bus" if want == "link" else "")
        elif 0 < len(rs) + tagged(layout, p) < 3:
            n = len(rs) + tagged(layout, p)
            yield p.line, f"{p.kind.name} {p.id} joins {n} line{'s' if n > 1 else ''}", \
                "join three or more parts, or draw a line between the parts instead of the bar"


def check_feed(layout):
    for p in layout.elements.values():
        if p.kind.name == "rail" and not any(r.b.el is p or (r.both and r.a.el is p) for r in lines_at(layout, p)):
            yield p.line, f"rail {p.id} has no supply", f"add power <regulator> -> {p.id}"
        if p.kind.name == "source" and any(r.kind == "power" and r.b.el is p for r in lines_at(layout, p)):
            yield p.line, f"source {p.id} takes power", "use a block for a part that is supplied, e.g. a charger"


def check_tag(layout):
    for r in layout.connections:
        if "tag" in r.conn.opts:  # prepare() left it a line
            yield r.line, f"{r.name}: a tag goes into another block or source, so it is drawn as a line", \
                "remove tag, or end the line at a block or source"


CHECKS = [
    Check("unconnected", "a block, source, bus or rail without any line", check_unconnected),
    Check("bar", "a bus with a line other than link, a rail with a line other than power, or a bar that "
          "joins fewer than three lines", check_bar),
    Check("power-feed", "a rail that nothing supplies, or a power source that takes power", check_feed),
    Check("tag", "a line marked as a tag that does not end at another block or source", check_tag),
    uml.CHECK_ATTACH,
]

EXAMPLE = """\
block
source bat : Battery | 3.6 V
package soc : nRF52840 {
  block cpu : Cortex-M4F
  block ram : RAM
}
block ldo : LDO | 1.8 V
bus i2c : I2C
block sht : SHT40
block lis : LIS2DH
block drv : LED driver
link cpu -> ram : AHB
link cpu -> i2c
link i2c -> sht
link i2c -> lis
link i2c -> drv
power bat -> ldo
power ldo -> soc : 1V8
"""

DOC = """\
Hardware block diagrams, e.g. of an IoT device: ICs and modules (block),
power sources, buses and power rails, inside packages (a SiP or SoC) and
boards. Line 1 of a label is the name, further lines are smaller.

A bus or rail is a bar: write `link cpu -> i2c` from the controller and
`link i2c -> dev` to each device, `power ldo -> v18` into a rail and
`power v18 -> dev` out of it. The bar grows across the flow to the devices
on its fuller side, so they hang side by side under it on straight lines,
and one bar replaces a line per device. `signal a -> b` is a directed line,
e.g. a GPIO to an LED driver; `power a -> b` a supply, e.g. to a whole
package (a line may end on a frame).

The placer lays the diagram out from top to bottom: power and controllers
above, the parts they drive below."""

PALETTE = {"power": "#C0392B", "power-fill": "#F6E0DD"}
STYLES = {**uml.STYLES, **uml.solid("link", "signal"), **line_styles("power", "power", 2.2),
          "source": "fill:{power-fill};stroke:{power};stroke-width:1.5",
          "tag-power": "fill:{power}", "tag-link": "fill:{muted}", "tag-signal": "fill:{muted}",
          "bus": "fill:{line};stroke:{fg};stroke-width:1.2",
          "rail": "fill:{power-fill};stroke:{power};stroke-width:1.2",
          "package": "fill:none;stroke:{fg};stroke-width:1.5",
          "board": "fill:none;stroke:{muted};stroke-width:1.2;stroke-dasharray:6 4"}

for _k in CONNECTIONS:
    if _k.name != "attach":
        _k.to_groups = True
        _k.options = {"tag": "draw the line as a tag inside b: the label of the line, or line 1 of the "
                             "label of a; b is a block or source"}


def prepare(model):
    """Each tagged line becomes a tag in the element at its end."""
    elements, conns = dict(model.elements), []
    for c in model.connections:
        a = model.elements.get(c.a.id)
        b = elements.get(c.b.id)
        if ("tag" not in c.opts and not (a and "tags" in a.opts)) or not b or b.kind not in ("block", "source") \
                or c.kind == "attach" or c.a.id == c.b.id:
            conns.append(c)  # with the option tag, check_tag reports it
            continue
        text = " ".join(c.label) or (a.label[0] if a and a.label else c.a.id)
        elements[b.id] = replace(b, opts={**b.opts, TAGS: b.opts.get(TAGS, []) + [(c.kind, text)],
                                          "~from": b.opts.get("~from", []) + [c.a.id]})
    return replace(model, elements=elements, connections=conns)

TYPE = DiagramType("block", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, placer=layered, example=EXAMPLE,
                   flags={"legend": "add a legend of the line kinds"}, palette=PALETTE, styles=STYLES,
                   element_options={}, connection_options={}, down=True, corner_radius=ROUND,
                   prepare=prepare)
