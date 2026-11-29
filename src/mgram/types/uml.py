# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Parts that the UML types class, component and state share: outlines, the note, styles."""
from __future__ import annotations

from ..labels import Block
from ..registry import Check, ConnectionKind, ElementKind, Symbol, half_size
from ..scene import Path, Rect
from ..theme import line_styles


def box(w=4, h=2, rx=0, cls="sym", extra=None):
    """make() of a rectangle, w x h grid units by default; extra(hw, hh) adds primitives."""
    def make(o, g):
        hw, hh = half_size(o, w, h, g)
        return Symbol([Rect(-hw, -hh, hw, hh, cls, rx)] + (extra(hw, hh) if extra else []), {}, (-hw, -hh, hw, hh))
    return make


def note(o, g):
    hw, hh = half_size(o, 4, 2, g)
    c = 8
    return Symbol([Path(f"M{-hw:g},{-hh:g} H{hw - c:g} L{hw:g},{-hh + c:g} V{hh:g} H{-hw:g} Z", "note"),
                   Path(f"M{hw - c:g},{-hh:g} V{-hh + c:g} H{hw:g}", "note")], {}, (-hw, -hh, hw, hh))


NOTE = ElementKind("note", note, "Note: a comment in a box with a folded corner; attach it to an element "
                   "with attach.", auto_ports=True, content=lambda el: [[Block(el.label)]])
ATTACH = ConnectionKind("attach", "links a note to what it explains: dotted line, no direction")


def check_attach(layout):
    for r in layout.connections:
        notes = [e.el.kind.name == "note" for e in (r.a, r.b)]
        if (r.kind == "attach") != any(notes):
            yield (r.line, f"{r.name}: attach links a note, and only attach does",
                   "use attach for a note, another kind between other elements")


CHECK_ATTACH = Check("attach", "attach without a note, or a note linked by another kind of line", check_attach)


def named(kinds):
    """The connection kinds, each with its name as legend entry: the catalog shows the line notation."""
    for k in kinds:
        k.legend = k.name
    return kinds


def solid(*names):
    return {k: v for n in names for k, v in line_styles(n, "fg", 1.3).items()}


def dashed(*names):
    return {k: v for n in names for k, v in line_styles(n, "fg", 1.3, "6 4").items()}


STYLES = {**line_styles("attach", "muted", 1.2, "2 3"),
          "i": "font-style:italic",
          "note": "fill:{surface};stroke:{muted};stroke-width:1.2;stroke-linejoin:round",
          "package": "fill:none;stroke:{muted};stroke-width:1.2"}
