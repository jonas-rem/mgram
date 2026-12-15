# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Diagram types by composition: element kinds, connection kinds, group kinds, checks, placer, build."""
from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.metadata import entry_points

from .dsl import MgramError
from .place import FLAGS as PLACER_FLAGS, OPTIONS as PLACER_OPTIONS
from .refs import REF

E, W, N, S = (1, 0), (-1, 0), (0, -1), (0, 1)
SIDES = {(1, 0): "east", (-1, 0): "west", (0, -1): "north", (0, 1): "south"}

GRID_ELEMENT_OPTIONS = {
    "rot": "rotation clockwise: 0, 90, 180 or 270",
    "mirror": "mirror the symbol (west <-> east) before rotating",
    "label": "label side: n, s, e, w, ne, nw, se or sw (default: a free side)",
}
SEPARATE = {"separate": "a line per connection, also between the same two elements (default: they share one)"}
GRID_CONNECTION_OPTIONS = {"flow": "draw a flow arrow on the longest segment"}
DETAIL = {"detail": "file of a detail diagram, relative to this file: marks the element; in Sphinx HTML "
                    "the element links to it"}
HIGHLIGHT = {"highlight": "draw the element in the highlight colours of the theme, e.g. the one under analysis"}
HL = {"sym": "hl", "sym-s": "hl", "head": "hl", "task": "hl", "fill": "hl-fill", "cell": "hl-fill",
      "line": "hl-line", "milestone": "hl-mark"}  # style class -> its highlighted style


def highlight(cls, opts):
    """Style class `cls`, or its highlighted style if opts has the flag highlight."""
    return HL.get(cls, cls) if "highlight" in opts else cls


END_LABELS = {"from": "text at the start of the line, e.g. a multiplicity: from=1",
              "to": "text at the end of the line, e.g. a multiplicity: to=0..*"}
BALL = 7  # radius of the ball of a provided interface, which a socket head cups
# head shape: (length along the line, how far the line stops short of its end so that it does not show inside)
HEADS = {"arrow": (10, 0), "open": (10, 0), "triangle": (14, 14), "diamond": (18, 18), "filled-diamond": (18, 18),
         "socket": (2 * BALL + 4, 4)}


def half_size(opts, w, h, grid):
    """Half width and height in px from the options w and h in grid units (defaults w, h)."""
    hw, hh = float(opts.get("w", w)) * grid / 2, float(opts.get("h", h)) * grid / 2
    if hw <= 0 or hh <= 0:
        raise ValueError("w and h must be positive")
    return hw, hh


@dataclass
class Port:
    """A connection point in symbol coordinates; (nx, ny) is the direction a line leaves it."""
    x: float
    y: float
    nx: int
    ny: int
    kind: str | None = None  # expected connection kind; a mismatch is a semantic finding
    role: str | None = None  # "in": lines end here, "out": lines start here
    need: bool = False  # a semantic check may require a connection
    family: str = ""  # a connection kind attaches only to ports of its families


@dataclass
class Symbol:
    prims: list  # scene primitives in symbol coordinates
    ports: dict
    box: tuple  # outline x0, y0, x1, y1
    glyphs: list = field(default_factory=list)  # scene.Text in symbol coordinates, drawn upright
    rot: int | None = None  # rotation set by the symbol's own options; overrides `rot`
    round: bool = False  # the outline is the ellipse inside `box`
    texts: list = field(default_factory=list)  # labels.Label in symbol coordinates, inside the outline


@dataclass
class ElementKind:
    name: str
    make: Callable[[dict, float], Symbol] | None = None  # (options, grid unit in px) -> Symbol; None: own build
    doc: str = ""
    title: str = ""  # short caption in the catalog
    options: dict = field(default_factory=dict)  # name -> doc
    default_port: str | None = None  # port used when a connection names the bare id
    hub: bool = False  # bare id: connections meet at the centre (junction)
    edge_ends: tuple = ()  # connection kinds that end on the outline when they name the bare id
    label_order: tuple | None = None  # preferred label sides
    label_inside: bool = False
    auto_ports: bool = False  # bare id or .n/.e/.s/.w: a point on the side facing the other end
    sink: bool = False  # the placer puts it after the elements it exchanges flows with
    anonymous: bool = False  # the id may be left out
    flags: tuple = ()  # bare flag option names (never mistaken for an id when anonymous)
    # (element) -> compartments: lists of labels.Block; the first is centred, the others are left-aligned
    # below a separator. The outline grows to fit them: make gets w and h in grid units.
    content: Callable | None = None
    pad: float = 8  # px between the content and the outline, left and right
    pad_y: float = 4  # px between the content and the outline, above and below
    span: bool = False  # bar: without w or h, it grows across the flow to the elements on its fuller side

    def all_options(self, dtype):
        fit = {"w": "minimum width in grid units", "h": "minimum height in grid units"} if self.content else {}
        return {**DETAIL, **REF, **dtype.element_options, **dtype.hint_options, **fit, **self.options}


@dataclass
class ConnectionKind:
    name: str
    doc: str
    legend: str | None = None  # legend text; None keeps the kind out of the legend
    head: str = ""  # shape at the end of each line, one of HEADS
    tail: str = ""  # shape at the start
    families: frozenset = frozenset({""})
    options: dict = field(default_factory=dict)
    layer: int = 1  # lower layers are drawn first
    label_on_line: bool = False  # the label sits on the line, which it interrupts, instead of beside it
    reverse: bool = False  # the placer puts b before a, e.g. a parent class above its subclass
    to_groups: bool = False  # a or b may name a group: the line ends on its frame
    merge: bool = False  # lines between the same two elements share one line, with a head at each end they reach

    def __post_init__(self):
        for h in (self.head, self.tail):
            if h and h not in HEADS:
                raise ValueError(f"{self.name}: unknown head '{h}' (heads: {', '.join(HEADS)})")

    @property
    def style(self):
        return f"line-{self.name}"

    @property
    def arrow_style(self):
        return f"arrow-{self.name}"

    def all_options(self, dtype):
        return {**REF, **dtype.connection_options, **self.options}


@dataclass
class GroupKind:
    name: str
    doc: str
    style: str = "frame"
    options: dict = field(default_factory=dict)
    anonymous: bool = False  # the id may be left out
    flags: tuple = ()  # bare flag option names (never mistaken for an id when anonymous)

    def all_options(self, dtype):
        return {**REF, **dtype.hint_options, **self.options}


@dataclass
class Check:
    """Semantic check: fn(layout) yields (line, message, fix)."""
    name: str
    doc: str
    fn: Callable


@dataclass
class DiagramType:
    name: str
    doc: str
    elements: list | dict
    connections: list | dict
    groups: list | dict = field(default_factory=dict)
    checks: list = field(default_factory=list)
    # (model, dtype, boxes, theme) -> place.Placement; boxes: {element id: outline (x0, y0, x1, y1)
    # around its anchor} in grid units
    placer: Callable | None = None
    build: Callable | None = None  # (model, dtype, theme) -> (scene, layout); replaces the grid pipeline
    prepare: Callable | None = None  # model -> the model that the grid pipeline lays out, e.g. lines as tags
    syntax: str = ""  # statement forms for `help`, in place of those of the grid pipeline
    example: str = ""
    guide: str = ""  # domain and layout guidelines for `help`, beyond syntax and checks
    flags: dict = field(default_factory=lambda: {"legend": "add a legend of the connection kinds"})
    palette: dict = field(default_factory=dict)
    styles: dict = field(default_factory=dict)
    families: dict = field(default_factory=lambda: {"": "plain"})  # port family -> name in messages
    element_options: dict = field(default_factory=lambda: dict(GRID_ELEMENT_OPTIONS))
    connection_options: dict = field(default_factory=lambda: dict(GRID_CONNECTION_OPTIONS))
    down: bool = False  # the placer lays the flow out from top to bottom by default
    corner_radius: float = 0  # px of the rounded line corners, unless the theme sets one

    def __post_init__(self):
        for a in ("elements", "connections", "groups"):
            v = getattr(self, a)
            if not isinstance(v, dict):
                setattr(self, a, {k.name: k for k in v})
        if self.placer:
            flag = "horizontal" if self.down else "vertical"
            self.flags = {**self.flags, flag: PLACER_FLAGS[flag]}
        if any(k.merge for k in self.connections.values()):
            self.flags = {**self.flags, **SEPARATE}

    @property
    def hint_options(self):
        return PLACER_OPTIONS if self.placer else {}

    def vocabulary(self):
        parts = [f"elements: {', '.join(self.elements)}", f"connections: {', '.join(self.connections)}"]
        if self.groups:
            parts.append(f"groups: {', '.join(self.groups)}")
        return "; ".join(parts + ["text, size, allow"])


BUILTIN = tuple(f"mgram.types.{m}:TYPE"
                for m in ("hydraulic", "dfd", "sequence", "classes", "component", "block", "state", "lsm", "gantt",
                          "packet", "layers", "stack", "ceremony"))
_types: dict = {}
_loaded = False


def register(dtype):
    _types[dtype.name] = dtype
    return dtype


def _load():
    global _loaded
    if _loaded:
        return
    _loaded = True
    loaders = [lambda s=s: getattr(importlib.import_module(s.split(":")[0]), s.split(":")[1]) for s in BUILTIN]
    loaders += [ep.load for ep in entry_points(group="mgram.types") if ep.value not in BUILTIN]
    for load in loaders:
        obj = load()
        register(obj if isinstance(obj, DiagramType) else obj())


def types():
    _load()
    return dict(_types)


def flag_words(dtype, kind, group=False):
    """Bare flag names of an anonymous element or group kind, empty for unknown or named kinds."""
    k = (dtype.groups if group else dtype.elements).get(kind) if dtype else None
    return set(k.flags) if k and k.anonymous else set()


def get(name):
    _load()
    if name not in _types:
        raise MgramError(f"unknown diagram type '{name}' (types: {', '.join(_types) or 'none'})", 1)
    return _types[name]
