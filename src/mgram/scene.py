# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Scene: positioned primitives with style classes, plus the semantic marks the checks use.

Coordinates are pixels, x to the right, y down. Primitives carry a style class, never a colour.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float
    cls: str = "sym"
    rx: float = 0
    ry: float | None = None
    line: int | None = None


@dataclass
class Circle:
    x: float
    y: float
    r: float
    cls: str = "sym"
    line: int | None = None


@dataclass
class Polyline:
    pts: list
    cls: str = "ln"
    line: int | None = None


@dataclass
class Polygon:
    pts: list
    cls: str = "sym"
    line: int | None = None


@dataclass
class Path:
    d: str
    cls: str = "sym"
    line: int | None = None


@dataclass
class Text:
    x: float
    y: float
    text: str
    cls: str = "t"
    anchor: str = "start"
    line: int | None = None


@dataclass
class Group:
    """Primitives in local coordinates: translate, then rotate clockwise (degrees), mirror x first."""
    items: list
    x: float = 0
    y: float = 0
    rot: int = 0
    mirror: bool = False
    line: int | None = None


# Semantic marks: what the geometric checks see.

@dataclass
class Shape:
    """Outline of an element. A zero-size box marks a point element (junction)."""
    id: str
    kind: str
    box: tuple
    line: int
    round: bool = False  # the outline is the ellipse inside box
    link: str | None = None  # detail diagram (detail=), as written in the source

    @property
    def point(self):
        return self.box[2] - self.box[0] < 0.5 and self.box[3] - self.box[1] < 0.5


@dataclass
class Wire:
    """A routed connection; `ends` are the element ids at its start and end, `heads` the lengths of the
    shapes there (0: none)."""
    id: str
    kind: str
    pts: list
    line: int
    ends: tuple = ()
    heads: tuple = (0, 0)

    @property
    def name(self):
        return f"{self.id} (line {self.line})"

    def segments(self):
        return list(zip(self.pts, self.pts[1:]))


@dataclass
class LabelBox:
    box: tuple
    lines: list
    owner: str
    line: int
    inside: str | None = None  # element id when the label belongs inside its outline
    on_line: bool = False  # sits on the line `owner`, which it interrupts


@dataclass
class Frame:
    id: str
    kind: str
    box: tuple
    line: int
    members: list = field(default_factory=list)


@dataclass
class Scene:
    title: str = "diagram"
    size: str = "medium"
    size_line: int = 1
    items: list = field(default_factory=list)
    elements: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    labels: list = field(default_factory=list)
    frames: list = field(default_factory=list)
    extents: list = field(default_factory=list)  # boxes of further content (legend, catalog marks)
    units: dict = field(default_factory=dict)  # source line -> refs.Unit: wraps its primitives in <g data-id>

    def add(self, *items):
        self.items.extend(items)

    def bounds(self):
        boxes = ([s.box for s in self.elements] + [l.box for l in self.labels] + [f.box for f in self.frames]
                 + [(x, y, x, y) for w in self.lines for x, y in w.pts] + self.extents)
        if not boxes:
            return 0, 0, 0, 0
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))
