"""multigram: diagrams from text files on a grid, with readability checks."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import check, grid, svg as _svg
from .dsl import MultigramError, Model, parse, validate
from .registry import DiagramType, get as get_type, register, types as diagram_types
from .scene import Scene
from .theme import DEFAULT as DEFAULT_THEME, Theme

__all__ = ["Diagram", "DiagramType", "MultigramError", "Theme", "catalog", "get_type", "parse", "register",
           "render", "diagram_types"]


@dataclass
class Diagram:
    scene: Scene
    theme: Theme
    findings: list = field(default_factory=list)
    model: Model | None = None
    layout: object = None

    @property
    def svg(self):
        """Standalone SVG with fixed size and background."""
        return _svg.render(self.scene, self.theme)

    @property
    def svg_inline(self):
        """SVG for inline use in HTML: scales to the page width."""
        return _svg.render(self.scene, self.theme, html=True)

    def png(self, path=None, scale=1.5):
        return _svg.png(self.svg, path, scale)

    def pdf(self, path=None):
        return _svg.pdf(self.svg, path)


def build(model, theme=None, title="diagram"):
    """Model -> Diagram: build the scene with the type's build (default: grid pipeline) and run all checks."""
    dtype = get_type(model.type)
    validate(model, dtype, check.check_names(dtype))
    theme = (theme or DEFAULT_THEME).for_type(dtype)
    scene, layout = (dtype.build or grid.build)(model, dtype, theme, title)
    findings = check.run(scene, layout, dtype, theme, model.allows)
    return Diagram(scene, theme, findings, model, layout)


def render(text, theme=None, title="diagram"):
    """Source text -> Diagram with .svg, .svg_inline, .findings, .png(), .pdf().

    Raises MultigramError (with .line) on a syntax error."""
    return build(parse(text), theme, title)


def catalog(type_name, theme=None):
    """All element kinds of a diagram type with their port names."""
    dtype = get_type(type_name)
    theme = (theme or DEFAULT_THEME).for_type(dtype)
    return Diagram(grid.catalog(dtype, theme), theme)
