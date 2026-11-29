# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""mgram: diagrams from text files on a grid, with readability checks."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from . import check, grid, refs as _refs, svg as _svg
from .dsl import SIZES, MgramError, Model, parse, validate
from .registry import DiagramType, get as get_type, register, types as diagram_types
from .scene import Scene
from .theme import DEFAULT as DEFAULT_THEME, Theme, load as load_theme

__all__ = ["Diagram", "DiagramType", "MgramError", "Theme", "catalog", "freeze", "get_type", "load_theme",
           "parse", "register", "render", "diagram_types"]


@dataclass
class Diagram:
    scene: Scene
    theme: Theme
    findings: list = field(default_factory=list)
    model: Model | None = None
    layout: object = None

    @property
    def svg(self):
        """Standalone SVG with fixed size and the background of the theme."""
        return _svg.render(self.scene, self.theme)

    @property
    def svg_inline(self):
        """SVG for inline use in HTML: scales to the page width; transparent with the default background."""
        return _svg.render(self.scene, self.theme, html=True)

    @property
    def elements(self):
        """[{id, refs, kind, bbox: [x, y, w, h]}] in SVG user units; a connection adds points."""
        return _refs.elements(self.scene)

    def png(self, path=None, scale=1.5):
        return _svg.png(self.svg, path, scale, self.theme.palette["bg"])

    def pdf(self, path=None):
        return _svg.pdf(self.svg, path)


def build(model, theme=None, title="diagram", base=None, size=None):
    """Model -> Diagram: build the scene with the type's build (default: grid pipeline) and run all checks.

    theme: a Theme, the name default or the path of a .toml theme file.
    size: small, medium, large or tall; replaces the size setting of the source."""
    if size is not None:
        if size not in SIZES:
            raise MgramError(f"unknown size '{size}' (sizes: {', '.join(SIZES)})")
        model = replace(model, size=size)
    dtype = get_type(model.type)
    validate(model, dtype, check.check_names(dtype))
    theme = load_theme(theme).for_type(dtype)
    scene, layout = (dtype.build or grid.build)(model, dtype, theme, title)
    scene.units = _refs.units(model, scene)
    findings = check.run(scene, layout, dtype, theme, model.allows, base)
    return Diagram(scene, theme, findings, model, layout)


def render(text, theme=None, title="diagram", base=None, size=None):
    """Source text -> Diagram with .svg, .svg_inline, .findings, .png(), .pdf(); theme and size as for build().

    base: directory of the source file, for detail= (default: the current directory).
    Raises MgramError (with .line) on a syntax error."""
    return build(parse(text), theme, title, base, size)


def freeze(text):
    """Write the placer's cells into the source as `col` and `row` on each element and group, in place
    of the hints there; all other text stays as it is, and the render stays the same. A source in
    which each element has `at` comes back unchanged."""
    model = parse(text)
    dtype = get_type(model.type)
    validate(model, dtype, check.check_names(dtype))
    if dtype.build:
        raise MgramError(f"{dtype.name} has no placer: the order of the statements is the layout, "
                             "so freeze has nothing to write", 1)
    if all(e.at is not None for e in model.elements.values()):
        return text
    theme = DEFAULT_THEME.for_type(dtype)
    cells = grid.positions(grid.prepare(model, dtype, theme), dtype, theme).cells
    rows = text.splitlines(keepends=True)
    for u in list(model.elements.values()) + list(model.groups.values()):
        head, colon, rest = rows[u.line - 1].partition(":")
        head = re.sub(r"\s+(?:col|row)=\S+", "", head)
        m = re.match(r"\s*\S+\s+\w+", head)
        col, row = cells[u.id]
        rows[u.line - 1] = f"{head[:m.end()]} col={col} row={row}{head[m.end():]}{colon}{rest}"
    return "".join(rows)


def catalog(type_name, theme=None):
    """All element kinds of a diagram type with their port names. A type with its own build has no
    symbols with ports; its catalog is its example, which uses each kind."""
    dtype = get_type(type_name)
    if dtype.build:
        return render(dtype.example, theme, f"{dtype.name} catalog")
    theme = load_theme(theme).for_type(dtype)
    return Diagram(grid.catalog(dtype, theme), theme)
