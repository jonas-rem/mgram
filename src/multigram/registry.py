"""Diagram types by composition: element kinds, connection kinds, group kinds, checks, placer, build."""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from typing import Callable

from .dsl import MultigramError

E, W, N, S = (1, 0), (-1, 0), (0, -1), (0, 1)
SIDES = {(1, 0): "east", (-1, 0): "west", (0, -1): "north", (0, 1): "south"}

GRID_ELEMENT_OPTIONS = {
    "rot": "rotation clockwise: 0, 90, 180 or 270",
    "mirror": "mirror the symbol (west <-> east) before rotating",
    "label": "label side: n, s, e, w, ne, nw, se or sw (default: a free side)",
}
GRID_CONNECTION_OPTIONS = {"flow": "draw a flow arrow on the longest segment"}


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


@dataclass
class ElementKind:
    name: str
    make: Callable[[dict], Symbol]
    doc: str
    title: str = ""  # short caption in the catalog
    options: dict = field(default_factory=dict)  # name -> doc
    default_port: str | None = None  # port used when a connection names the bare id
    hub: bool = False  # bare id: connections meet at the centre (junction)
    edge_ends: tuple = ()  # connection kinds that end on the outline when they name the bare id
    label_order: tuple | None = None  # preferred label sides
    label_inside: bool = False

    def all_options(self, dtype):
        return {**dtype.element_options, **self.options}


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
    placer: Callable | None = None  # model -> {element id: (x, y)} in grid units
    build: Callable | None = None  # (model, dtype, theme) -> (scene, layout); replaces the grid pipeline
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

    def vocabulary(self):
        parts = [f"elements: {', '.join(self.elements)}", f"connections: {', '.join(self.connections)}"]
        if self.groups:
            parts.append(f"groups: {', '.join(self.groups)}")
        return "; ".join(parts + ["text, size, allow"])


BUILTIN = ("multigram.types.hydraulic:TYPE",)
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
