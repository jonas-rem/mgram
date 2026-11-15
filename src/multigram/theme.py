"""Themes: style classes to CSS, plus the layout and check constants.

Built-in themes are `default` and `dark`. A theme file in TOML extends one of them:

  extends = "dark"          # default or dark (default: default)
  font_size = 13            # also small_size, big_size, line_height
  [palette]                 # colour keys of the core and of the diagram types
  boundary = "#FF8A80"
  [fonts]                   # html: inline SVG in HTML; file: SVG, PNG and PDF files
  html = "Inter, sans-serif"
  [styles]                  # style class -> CSS; {key} takes a palette colour, font or size
  frame = "fill:none;stroke:{line};stroke-width:1.5"
"""
from __future__ import annotations

import string
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from .dsl import MultigramError
from .geometry import num

PALETTE = dict(fg="#3B3B3B", muted="#5C5F62", bg="#FFFFFF", surface="#F6F6F4", line="#B4B6B8")
DARK = dict(fg="#DADCDE", muted="#A9ADB2", bg="#1E1F22", surface="#2B2D31", line="#6E7379")
FONTS = {"html": "Lato, 'IBM Plex Sans', 'DejaVu Sans', Arial, sans-serif",
         "file": "'DejaVu Sans', Arial, sans-serif"}

STYLES = {
    "t": "font-family:{sans};font-size:{font_size}px;fill:{fg}",
    "b": "font-weight:600",
    "small": "font-size:{small_size}px",
    "big": "font-size:{big_size}px;font-weight:700",
    "muted": "fill:{muted}",
    "halo": "stroke:{bg};stroke-width:4px;stroke-linejoin:round;fill:{bg}",
    "sym": "fill:{bg};stroke:{fg};stroke-width:1.5",
    "sym-s": "fill:{surface};stroke:{fg};stroke-width:1.5",
    "sym-f": "fill:{fg};stroke:{fg};stroke-width:1.5",
    "ln": "fill:none;stroke:{fg};stroke-width:1.5;stroke-linejoin:round",
    "ln-thick": "fill:none;stroke:{fg};stroke-width:3;stroke-linejoin:round",
    "strat": "fill:none;stroke:{muted};stroke-width:1.2;stroke-dasharray:5 4",
    "gap": "fill:none;stroke:{bg};stroke-width:8",
    "frame": "fill:none;stroke:{line};stroke-width:1.2;stroke-dasharray:6 4",
    "line": "fill:none;stroke:{fg};stroke-width:1.5",
    "arrow": "fill:{fg};stroke:none",
    "head-open": "fill:none;stroke:{fg};stroke-width:1.3;stroke-linejoin:miter",
    "head-hollow": "fill:{bg};stroke:{fg};stroke-width:1.3;stroke-linejoin:miter",
    "head-filled": "fill:{fg};stroke:{fg};stroke-width:1.3;stroke-linejoin:miter",
}

SIZES = {"small": (360, 300), "medium": (720, 540), "large": (1100, 720), "tall": (720, 1000)}
CONSTANTS = ("font_size", "small_size", "big_size", "line_height")


def line_styles(name, color, width, dash=""):
    """CSS for connection kind `name`: classes line-<name> and arrow-<name>."""
    return {f"line-{name}": f"fill:none;stroke:{{{color}}};stroke-width:{width}"
                            + (f";stroke-dasharray:{dash}" if dash else ""),
            f"arrow-{name}": f"fill:{{{color}}};stroke:none"}


@dataclass(frozen=True)
class Theme:
    palette: dict = field(default_factory=lambda: dict(PALETTE))
    styles: dict = field(default_factory=lambda: dict(STYLES))
    fonts: dict = field(default_factory=lambda: dict(FONTS))
    base: str = "default"  # built-in theme it extends; selects the palette variant of a diagram type
    grid: float = 20
    line_height: float = 15
    font_size: float = 12
    small_size: float = 10.5
    big_size: float = 15
    min_space: float = 8
    crossing_limit: int = 20
    pad: float = 14
    sizes: dict = field(default_factory=lambda: dict(SIZES))

    def for_type(self, dtype):
        """Add the defaults of a diagram type; the theme's own entries win."""
        palette = {**dtype.palette, **dtype.palettes.get(self.base, {}), **self.palette}
        return replace(self, palette=palette, styles={**self.styles, **{
            k: v for k, v in dtype.styles.items() if k not in self.styles}})

    def values(self, html=False):
        return dict(self.palette, sans=self.fonts["html" if html else "file"], font_size=num(self.font_size),
                    small_size=num(self.small_size), big_size=num(self.big_size))

    def css(self, html=False, used=None):
        """CSS of the style classes in `used` (default: all)."""
        values = self.values(html)
        return "".join(f".mg .{k}{{{v.format(**values)}}}\n" for k, v in self.styles.items()
                       if used is None or k in used)


DEFAULT = Theme()
THEMES = {"default": DEFAULT, "dark": Theme(palette=dict(DARK), base="dark")}


def load(theme=None):
    """A Theme from a Theme, a built-in name, or a path to a .toml file; None gives the default."""
    if theme is None or isinstance(theme, Theme):
        return theme or DEFAULT
    if isinstance(theme, str) and theme in THEMES:
        return THEMES[theme]
    try:
        data = tomllib.loads(Path(theme).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise MultigramError(f"theme '{theme}': {e} (built-in themes: {', '.join(THEMES)})") from e
    try:
        return parse(data)
    except ValueError as e:
        raise MultigramError(f"theme {theme}: {e}") from e


def known(attr):
    """Keys of the core and of all diagram types in `palette` or `styles`."""
    from .registry import types
    keys = dict(getattr(DEFAULT, attr))
    for t in types().values():
        keys.update(getattr(t, attr))
    return keys


def parse(data):
    """A Theme from the tables of a theme file."""
    def check(where, keys, valid):
        bad = sorted(set(keys) - set(valid))
        if bad:
            raise ValueError(f"unknown {where} {', '.join(bad)} (valid: {', '.join(valid)})")

    tables = ("palette", "fonts", "styles")
    check("key", data, ("extends",) + tables + CONSTANTS)
    base = data.get("extends", "default")
    if base not in THEMES:
        raise ValueError(f"extends = '{base}': not a built-in theme ({', '.join(THEMES)})")
    for t, valid in (("palette", known("palette")), ("fonts", FONTS), ("styles", known("styles"))):
        if not isinstance(data.get(t, {}), dict):
            raise ValueError(f"{t} must be a table")
        check(f"{t} key", data.get(t, {}), valid)
        if not all(isinstance(v, str) for v in data.get(t, {}).values()):
            raise ValueError(f"the values of {t} must be strings")
    for k in CONSTANTS:
        if k in data and (not isinstance(data[k], (int, float)) or data[k] <= 0):
            raise ValueError(f"{k} must be a positive number")
    b = THEMES[base]
    theme = replace(b, base=base, palette={**b.palette, **data.get("palette", {})},
                    fonts={**b.fonts, **data.get("fonts", {})}, styles={**b.styles, **data.get("styles", {})},
                    **{k: data[k] for k in CONSTANTS if k in data})
    fields = set(theme.values()) | set(known("palette"))
    for k, v in data.get("styles", {}).items():
        names = {f for _, f, _, _ in string.Formatter().parse(v) if f is not None}
        check(f"placeholder in style {k}:", names, sorted(fields))
    return theme
