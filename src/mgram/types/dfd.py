# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Data flow diagrams (DFD) for threat modelling, after Shostack."""
from __future__ import annotations

from ..place import layered
from ..registry import HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind, Symbol, half_size
from ..scene import Path, Polyline, Rect
from ..theme import ROUND, line_styles


def external(o, g):
    hw, hh = half_size(o, 4.5, 2.5, g)
    return Symbol([Rect(-hw, -hh, hw, hh, "sym-s")], {}, (-hw, -hh, hw, hh))


def ellipse(a, b):
    return Path(f"M{-a:g},0 A{a:g},{b:g} 0 1 0 {a:g},0 A{a:g},{b:g} 0 1 0 {-a:g},0 Z", "sym-s")


def process(o, g):
    hw, hh = half_size(o, 4, 4, g)
    return Symbol([ellipse(hw, hh)], {}, (-hw, -hh, hw, hh), round=True)


def multiprocess(o, g):
    hw, hh = half_size(o, 4, 4, g)
    return Symbol([ellipse(hw, hh), ellipse(hw - 4, hh - 4)], {}, (-hw, -hh, hw, hh), round=True)


def store(o, g):
    hw, hh = half_size(o, 4.5, 2, g)
    return Symbol([Rect(-hw, -hh, hw, hh, "fill"), Polyline([(-hw, -hh), (hw, -hh)], "line"),
                   Polyline([(-hw, hh), (hw, hh)], "line")], {}, (-hw, -hh, hw, hh))


def kind(name, make, doc, title, w, h, sink=False):
    return ElementKind(name, make, f"{doc} Default size {w} x {h}.", title,
                       {"w": f"width in grid units (default {w})", "h": f"height in grid units (default {h})", **HIGHLIGHT},
                       label_inside=True, auto_ports=True, sink=sink)


ELEMENTS = [
    kind("external", external, "External entity: a person or system outside your control.",
         "external entity", 4.5, 2.5),
    kind("process", process, "Process: code that you run.", "process", 4, 4),
    kind("multiprocess", multiprocess, "Complex process, drawn in more detail elsewhere (see detail=).",
         "complex process", 4, 4),
    kind("store", store, "Data store: a file, database or queue.", "data store", 4.5, 2, sink=True),
]

CONNECTIONS = [ConnectionKind("flow", "data flow from a to b; the label names the data", head="arrow",
                              label_on_line=True, merge=True)]

GROUPS = [GroupKind("boundary", "trust boundary: a dashed red frame around the elements that trust each other",
                    style="boundary")]

PALETTE = dict(boundary="#C62828")
STYLES = {"boundary": "fill:none;stroke:{boundary};stroke-width:1.5;stroke-dasharray:7 4",
          "fill": "fill:{surface};stroke:none", **line_styles("flow", "fg", 1.3)}


# ---------------------------------------------------------------- semantic checks

def flows(layout, p):
    ins = [r for r in layout.statements if r.b.el is p]
    outs = [r for r in layout.statements if r.a.el is p]
    return ins, outs


def check_label(layout):
    for r in layout.statements:
        if not r.conn.label:
            yield r.line, f"{r.name} has no label", "name the data after ':'"


def check_process(layout):
    procs = {"process", "multiprocess"}
    for r in layout.statements:
        a, b = r.a.el, r.b.el
        if a is b:
            yield r.line, f"{r.name} starts and ends at {a.id}", "remove the flow"
        elif a.kind.name not in procs and b.kind.name not in procs:
            yield (r.line, f"{r.name} connects {a.kind.name} {a.id} and {b.kind.name} {b.id} without a process",
                   "let a process between them handle the data")
    for p in layout.elements.values():
        ins, outs = flows(layout, p)
        if p.kind.name in procs and (ins or outs) and not (ins and outs):
            what = "inflow" if outs else "outflow"
            yield p.line, f"{p.kind.name} {p.id} has no {what}", f"add the {what} or remove {p.id}"


def check_unconnected(layout):
    for p in layout.elements.values():
        if not any(flows(layout, p)):
            yield p.line, f"{p.kind.name} {p.id} has no data flow", f"connect {p.id} or remove it"


CHECKS = [
    Check("flow-label", "a data flow without a label that names the data", check_label),
    Check("flow-process", "a flow that does not go through a process (store or external entity on both "
          "ends, or a loop), or a process with flows in only one direction", check_process),
    Check("unconnected", "an element without any data flow", check_unconnected),
]

EXAMPLE = """\
dfd
external phone : Phone app
boundary node : Sensor node {
  process fw : Firmware
  store flash : Flash log
}
boundary cloud : Cloud backend {
  process broker : Broker
}
flow phone -> fw : BLE config
flow fw -> phone : readings
flow fw -> flash : record
flow fw -> broker : MQTT/TLS
flow broker -> fw : firmware
"""

DOC = """\
Data flow diagrams for threat modelling (Shostack): external entities,
processes, data stores, data flows and trust boundaries. Labels sit inside
the elements; w and h set the size, and label-fit reports a label that does
not fit. A flow that names the bare id attaches to the side that faces the
other end; .n, .e, .s or .w (`web.n`) select a side.

All flows between two elements share one line, with an arrow head at each
end that receives data. Its label has a row per flow; when the flows run
both ways, each row carries the direction of its flow along the labelled
segment (`notify →`, `← firmware`, `↓ record`). Only flows that name the
same sides (or none) and have no via share a line; the flag separate draws
a line per flow. The first flow between two
elements sets their order: write the main direction first, `a -> b` before
`b -> a`."""

GUIDE = """\
- Start with a context diagram: the system as one `multiprocess` and its
  external entities. Give the multiprocess `detail=<file>` and draw its
  inside as a second diagram.
- Draw a trust boundary (`boundary`) wherever the privilege, the owner or
  the trust changes: device and cloud, kernel and user space, two vendors,
  a network that an attacker can reach. Each flow that crosses a boundary is
  a place to analyse for threats, so the boundaries are the claim of most
  threat-model diagrams.
- Keep external entities (people, third-party services, other vendors'
  devices) outside the boundaries of your system.
- Place each store inside the boundary of the process that owns it.
- Name the data in the flow label, and add the protocol when it matters for
  a threat (`readings | MQTT/TLS`). Two directions with different data are
  two flows.
- Draw what the system does, not what it should do: a flow that exists but
  is unwanted is a finding of the threat model, not something to leave out."""

TYPE = DiagramType(
    "dfd", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, placer=layered, example=EXAMPLE, guide=GUIDE,
    flags={}, palette=PALETTE, styles=STYLES, element_options={}, connection_options={}, corner_radius=ROUND)
