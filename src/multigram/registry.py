"""Diagram types by composition: element kinds, connection kinds, group kinds, checks, placer, build."""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from typing import Callable

from .dsl import MultigramError
from .place import FLAGS as PLACER_FLAGS, OPTIONS as PLACER_OPTIONS

E, W, N, S = (1, 0), (-1, 0), (0, -1), (0, 1)
SIDES = {(1, 0): "east", (-1, 0): "west", (0, -1): "north", (0, 1): "south"}

GRID_ELEMENT_OPTIONS = {
    "rot": "rotation clockwise: 0, 90, 180 or 270",
    "mirror": "mirror the symbol (west <-> east) before rotating",
    "label": "label side: n, s, e, w, ne, nw, se or sw (default: a free side)",
}
GRID_CONNECTION_OPTIONS = {"flow": "draw a flow arrow on the longest segment"}
DETAIL = {"detail": "file of a detail diagram, relative to this file: marks the element; in Sphinx HTML "
                    "the element links to it"}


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


@dataclass
class ElementKind:
    name: str
    make: Callable[[dict, float], Symbol]  # (options, grid unit in px) -> Symbol
    doc: str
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

    def all_options(self, dtype):
        return {**DETAIL, **dtype.element_options, **dtype.hint_options, **self.options}


@dataclass
class ConnectionKind:
    name: str
    doc: str
    legend: str | None = None  # legend text; None keeps the kind out of the legend
    style: str | None = None  # default line-<name>, arrow heads arrow-<name>
    arrow: str = ""  # "end": arrow head at the end of each line
    families: frozenset = frozenset({""})
    options: dict = field(default_factory=dict)
    layer: int = 1  # lower layers are drawn first
    label_on_line: bool = False  # the label sits on the line, which it interrupts, instead of beside it

    def __post_init__(self):
        self.style = self.style or f"line-{self.name}"

    @property
    def arrow_style(self):
        return self.style.replace("line-", "arrow-", 1) if self.style.startswith("line-") else "arrow"

    def all_options(self, dtype):
        return {**dtype.connection_options, **self.options}


@dataclass
class GroupKind:
    name: str
    doc: str
    style: str = "frame"
    options: dict = field(default_factory=dict)
    anonymous: bool = False  # the id may be left out

    def all_options(self, dtype):
        return {**dtype.hint_options, **self.options}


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
    syntax: str = ""  # statement forms for `help`, in place of those of the grid pipeline
    example: str = ""
    flags: dict = field(default_factory=lambda: {"legend": "add a legend of the connection kinds"})
    palette: dict = field(default_factory=dict)
    styles: dict = field(default_factory=dict)
    families: dict = field(default_factory=lambda: {"": "plain"})  # port family -> name in messages
    element_options: dict = field(default_factory=lambda: dict(GRID_ELEMENT_OPTIONS))
    connection_options: dict = field(default_factory=lambda: dict(GRID_CONNECTION_OPTIONS))

    def __post_init__(self):
        for a in ("elements", "connections", "groups"):
            v = getattr(self, a)
            if not isinstance(v, dict):
                setattr(self, a, {k.name: k for k in v})
        if self.placer:
            self.flags = {**self.flags, **PLACER_FLAGS}

    @property
    def hint_options(self):
        return PLACER_OPTIONS if self.placer else {}

    def vocabulary(self):
        parts = [f"elements: {', '.join(self.elements)}", f"connections: {', '.join(self.connections)}"]
        if self.groups:
            parts.append(f"groups: {', '.join(self.groups)}")
        return "; ".join(parts + ["text, size, allow"])


BUILTIN = ("multigram.types.hydraulic:TYPE", "multigram.types.dfd:TYPE", "multigram.types.sequence:TYPE")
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
    specs = [(s, lambda s=s: getattr(importlib.import_module(s.split(":")[0]), s.split(":")[1]))
             for s in BUILTIN]
    specs += [(ep.value, ep.load) for ep in entry_points(group="multigram.types") if ep.value not in BUILTIN]
    for _, load in specs:
        obj = load()
        register(obj if isinstance(obj, DiagramType) else obj())


def types():
    _load()
    return dict(_types)


def get(name):
    _load()
    if name not in _types:
        raise MultigramError(f"unknown diagram type '{name}' (types: {', '.join(_types) or 'none'})", 1)
    return _types[name]
