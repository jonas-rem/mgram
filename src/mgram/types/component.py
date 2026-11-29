# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""UML component diagrams: components, interfaces and their dependencies, in packages, nodes and layers; also
the plain block diagram of an architecture."""
from __future__ import annotations

from ..labels import Block
from ..place import layered
from ..registry import BALL, GRID_ELEMENT_OPTIONS, HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind, Symbol
from ..scene import Circle, Rect
from ..theme import ROUND
from . import uml


def icon(hw, hh):
    """The component icon in the top right corner: a box with two tabs on its left side."""
    x, y = hw - 17, -hh + 6
    return [Rect(x, y, x + 11, y + 13, "icon"), Rect(x - 3, y + 2.5, x + 3, y + 5, "icon"),
            Rect(x - 3, y + 8, x + 3, y + 10.5, "icon")]


def ball(o, g):
    return Symbol([Circle(0, 0, BALL)], {}, (-BALL, -BALL, BALL, BALL), round=True)


def content(el):
    lines = el.label or [el.id]
    return [[Block(lines[:1], "b")] + ([Block(lines[1:], "small")] if lines[1:] else [])]


ELEMENTS = [
    ElementKind("component", uml.box(5, 2.5, cls="sym-s", extra=icon), "Component: a replaceable part with interfaces, "
                "e.g. a library, task or service; line 1 is the name, further lines are smaller.",
                options=HIGHLIGHT, auto_ports=True, content=content, pad=24),
    ElementKind("block", uml.box(5, 2.5, cls="sym-s"), "Block: a plain box for hardware, a device or an external "
                "system.", options=HIGHLIGHT, auto_ports=True, content=content),
    ElementKind("interface", ball, "Interface as a ball (lollipop), the label beside it: provides draws the "
                "stick to its provider, requires the socket of a user.", "",
                {"label": GRID_ELEMENT_OPTIONS["label"]}, auto_ports=True),
    uml.NOTE,
]

CONNECTIONS = uml.named([
    ConnectionKind("uses", "a depends on b: dashed, open arrow at b; the label may name the protocol or "
                   "call", head="open", label_on_line=True),
    ConnectionKind("link", "a and b communicate, e.g. over a bus or radio: solid line; the label names it",
                   label_on_line=True),
    ConnectionKind("provides", "component a implements interface b: the stick of the ball; b sits before a",
                   reverse=True),
    ConnectionKind("requires", "component a needs interface b: a socket around the ball", head="socket"),
    uml.ATTACH,
])

GROUPS = [
    GroupKind("package", "a set of components, e.g. a library or a repository: a thin frame", "package"),
    GroupKind("node", "a device or runtime that runs its members, e.g. an MCU or a server: a solid frame", "node"),
    GroupKind("layer", "a layer of an architecture: a dashed frame", "layer"),
]


# ---------------------------------------------------------------- semantic checks

def check_unconnected(layout):
    used = {e.el.id for r in layout.connections for e in (r.a, r.b)}
    for p in layout.elements.values():
        if p.id not in used and p.kind.name != "note":
            yield p.line, f"{p.kind.name} {p.id} has no line", f"connect {p.id} or remove it"


def check_interface(layout):
    for r in layout.connections:
        ball_end = [e.el.kind.name == "interface" for e in (r.a, r.b)]
        if r.kind in ("provides", "requires") and ball_end != [False, True]:
            yield r.line, f"{r.name}: {r.kind} leads from a component to an interface", \
                "swap the ends, or use uses between two components"
        elif r.kind in ("uses", "link") and any(ball_end):
            yield r.line, f"{r.name}: an interface takes provides and requires lines", \
                f"write provides or requires instead of {r.kind}"


CHECKS = [
    Check("unconnected", "a component, block or interface without any line", check_unconnected),
    Check("interface-line", "provides or requires not from a component to an interface, or another kind at "
          "an interface", check_interface),
    uml.CHECK_ATTACH,
]

EXAMPLE = """\
component
layer app : Application {
  component meas : Measurement | samples every 60 s
}
layer svc : Services {
  component log : Data logger
  interface istore : Storage
}
node mcu : nRF52840 {
  component flashdrv : Flash driver
}
block sht : SHT40 | sensor
uses meas -> log : append
provides flashdrv -> istore
requires log -> istore
link meas -> sht : I2C
"""

DOC = """\
UML component diagrams and block diagrams of an architecture: components,
plain blocks, interfaces and their dependencies, inside packages, nodes and
layers, which nest. Line 1 of a label is the name, further lines are
smaller. A box grows with its label.

An interface is a ball: `provides comp -> iface` draws the stick to the
component that implements it, `requires user -> iface` the socket of a
component that needs it. `uses a -> b` is a plain dependency, `link a -> b`
a connection without direction, such as a bus or a radio link.

The placer lays the diagram out from top to bottom: a user sits above what
it uses, so the layers of an architecture read downwards."""

GUIDE = """\
- Prefer `link` for bidirectional protocol, bus or network channels (e.g.
  HTTPS, I2C, BLE) where an arrow would be misread as data-flow direction.
- Reserve `uses` for unambiguous one-way dependencies (a calls or depends on
  b); avoid it for pull/fetch interactions where request and data run in
  opposite directions.
- Use `dfd` instead of `component` when data-flow direction is the primary
  claim of the diagram."""

STYLES = {**uml.STYLES, **uml.dashed("uses"), **uml.solid("link", "provides", "requires"),
          "icon": "fill:{bg};stroke:{fg};stroke-width:1",
          "node": "fill:none;stroke:{fg};stroke-width:1.5",
          "layer": "fill:none;stroke:{muted};stroke-width:1;stroke-dasharray:6 4"}

TYPE = DiagramType("component", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, placer=layered, example=EXAMPLE,
                   guide=GUIDE, flags={}, styles=STYLES, element_options={}, connection_options={}, down=True,
                   corner_radius=ROUND)
