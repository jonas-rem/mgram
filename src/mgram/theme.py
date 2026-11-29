# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Themes: style classes to CSS, plus the layout and check constants.

The default theme is the only built-in. A theme file in TOML overrides parts of it:

  font_size = 13            # also small_size, big_size, line_height
  corner_radius = 8         # px of the rounded corners of lines; 0: sharp; default: per diagram type
  [palette]                 # colour keys of the core and of the diagram types
  accent = "#1565C0"        # tints surface, line and muted unless the file sets them
  highlight = "#DF8F3A"     # outline of an element with the flag highlight; mixed with bg to highlight-fill
  boundary = "#FF8A80"
  [palette.dark]            # optional dark-mode palette overrides for HTML inline SVGs
  fg = "#E2E4E9"
  bg = "#181A1F"
  [fonts]                   # html: inline SVG in HTML; file: SVG, PNG and PDF files
  html = "Inter, sans-serif"
  [styles]                  # style class -> CSS; {key} takes a palette colour, font or size
  frame = "fill:none;stroke:{line};stroke-width:1.5"
"""
from __future__ import annotations

import re
import string
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from .dsl import MgramError
from .geometry import num

PALETTE = {"fg": "#3B3B3B", "muted": "#5C5F62", "bg": "#FFFFFF", "surface": "#F8F8F7", "line": "#B4B6B8",
           "highlight": "#DF8F3A", "highlight-fill": "#F9E9D8"}
DARK_PALETTE = {"fg": "#E2E4E9", "muted": "#9EA3AE", "bg": "#181A1F", "surface": "#23262E", "line": "#4B505C",
                "highlight": "#E8A04C", "highlight-fill": "#423528"}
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
    "hl": "fill:{highlight-fill};stroke:{highlight};stroke-width:1.5",
    "hl-fill": "fill:{highlight-fill};stroke:none",
    "hl-line": "fill:none;stroke:{highlight};stroke-width:1.5",
    "hl-mark": "fill:{highlight};stroke:{fg};stroke-width:1;stroke-linejoin:round",
}

MIX = dict(surface=("bg", 0.09), line=("bg", 0.5), muted=("fg", 0.5))  # key: (mixed with, share of accent)
HIGHLIGHT_MIX = {"highlight-fill": ("bg", 0.2)}
HEX = r"#[0-9a-fA-F]{6}"
ROUND = 8  # corner radius of the lines in the types that round them
SIZES = {"small": (360, 300), "medium": (720, 540), "large": (1100, 720), "tall": (720, 1000)}
CONSTANTS = ("font_size", "small_size", "big_size", "line_height")


def line_styles(name, color, width, dash=""):
    """CSS for connection kind `name`: classes line-<name> and arrow-<name>."""
    return {f"line-{name}": f"fill:none;stroke:{{{color}}};stroke-width:{width}"
                            + (f";stroke-dasharray:{dash}" if dash else ""),
            f"arrow-{name}": f"fill:{{{color}}};stroke:none"}


def dark_vars(palette, keys=None):
    return ";".join(f"--mg-{k}:{palette[k]}" for k in palette if keys is None or k in keys)


def dark_rules(selector, body):
    return (f'html[data-theme="dark"] {selector},body[data-theme="dark"] {selector},html.dark {selector}{{{body}}}\n'
            f'@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]):not(.light) '
            f'body:not([data-theme="light"]) {selector}{{{body}}}}}\n')


@dataclass(frozen=True)
class Theme:
    palette: dict = field(default_factory=lambda: dict(PALETTE))
    dark_palette: dict = field(default_factory=dict)
    styles: dict = field(default_factory=lambda: dict(STYLES))
    fonts: dict = field(default_factory=lambda: dict(FONTS))
    grid: float = 20
    line_height: float = 15
    font_size: float = 12
    small_size: float = 10.5
    big_size: float = 15
    min_space: float = 8
    crossing_limit: int = 20
    pad: float = 14
    sizes: dict = field(default_factory=lambda: dict(SIZES))
    corner_radius: float | None = None  # None: the default of the diagram type

    def for_type(self, dtype):
        """Add the defaults of a diagram type; the theme's own entries win."""
        palette = {**dtype.palette, **self.palette}
        return replace(self, palette=palette, styles={**self.styles, **{
            k: v for k, v in dtype.styles.items() if k not in self.styles}},
            corner_radius=dtype.corner_radius if self.corner_radius is None else self.corner_radius)

    def values(self, html=False):
        return dict(self.palette, sans=self.fonts["html" if html else "file"], font_size=num(self.font_size),
                    small_size=num(self.small_size), big_size=num(self.big_size))

    def uses_vars(self, html=False):
        return html and (self.palette["bg"] == PALETTE["bg"] or bool(self.dark_palette))

    def css(self, html=False, used=None, scope=".mg"):
        """CSS of the style classes in `used` (default: all)."""
        values = self.values(html)
        items = [(k, v) for k, v in self.styles.items() if used is None or k in used]
        if not self.uses_vars(html):
            return "".join(f"{scope} .{k}{{{v.format(**values)}}}\n" for k, v in items)
        var_values = {**values, **{k: f"var(--mg-{k})" for k in self.palette}}
        used_vars = {f for _, v in items for _, f, _, _ in string.Formatter().parse(v) if f in self.palette}
        if self.palette["bg"] != PALETTE["bg"]:
            used_vars.add("bg")
        decl = dark_vars(self.palette, used_vars)
        head = f"{scope}{{{decl}}}\n" if decl else ""
        dark = dark_rules(scope, dark_vars(self.dark_palette, used_vars)) if self.dark_palette and used_vars else ""
        return head + dark + "".join(f"{scope} .{k}{{{v.format(**var_values)}}}\n" for k, v in items)


DEFAULT = Theme()


def load(theme=None):
    """A Theme from a Theme, the name default, or a path to a .toml file; None gives the default."""
    if theme is None or theme == "default":
        return DEFAULT
    if isinstance(theme, Theme):
        return theme
    try:
        data = tomllib.loads(Path(theme).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise MgramError(f"theme '{theme}': {e} (give default or a .toml file)") from e
    try:
        return parse(data)
    except ValueError as e:
        raise MgramError(f"theme {theme}: {e}") from e


def rgb(name, value, source="accent"):
    if not re.fullmatch(HEX, value):
        raise ValueError(f"palette {name} must be a hex colour like #1565C0"
                         + ("" if name == source else f" to mix it with {source}") + f", not {value!r}")
    return [int(value[i:i + 2], 16) for i in (1, 3, 5)]


def tints(palette, source="accent", mix=MIX):
    """Colours mixed from palette `source` with bg or fg, after `mix`."""
    a = rgb(source, palette[source], source)
    return {k: "#" + "".join(f"{round(x * s + y * (1 - s)):02X}" for x, y in zip(a, rgb(base, palette[base], source)))
            for k, (base, s) in mix.items()}


def known(attr):
    """Keys of the core and of all diagram types in `palette` or `styles`."""
    from .registry import types
    keys = dict(getattr(DEFAULT, attr), **({"accent": ""} if attr == "palette" else {}))
    for t in types().values():
        keys.update(getattr(t, attr))
    return keys


def _mix_palette(base, own):
    palette = {**base, **own}
    if "accent" in palette:
        palette = {**palette, **tints(palette), **own}
    if "highlight" in own or re.fullmatch(HEX, own.get("bg", "")):
        palette = {**palette, **tints(palette, "highlight", HIGHLIGHT_MIX), **own}
    return palette


def parse(data):
    """A Theme from the tables of a theme file."""
    def check(where, keys, valid):
        bad = sorted(set(keys) - set(valid))
        if bad:
            raise ValueError(f"unknown {where} {', '.join(bad)} (valid: {', '.join(valid)})")

    def validate_table(name, table, valid):
        if not isinstance(table, dict):
            raise ValueError(f"{name} must be a table")
        check(f"{name} key", table, valid)
        if not all(isinstance(v, str) for v in table.values()):
            raise ValueError(f"the values of {name} must be strings")
        if any("<" in v for v in table.values()):
            raise ValueError(f"the values of {name} must not contain '<'")

    tables = ("palette", "fonts", "styles")
    check("key", data, tables + CONSTANTS + ("corner_radius",))
    raw_palette = data.get("palette", {})
    if not isinstance(raw_palette, dict):
        raise ValueError("palette must be a table")
    dark_own = raw_palette.get("dark")
    own = {k: v for k, v in raw_palette.items() if k != "dark"}
    validate_table("palette", own, known("palette"))
    if dark_own is not None:
        validate_table("palette.dark", dark_own, known("palette"))
    validate_table("fonts", data.get("fonts", {}), FONTS)
    validate_table("styles", data.get("styles", {}), known("styles"))
    for k in CONSTANTS:
        if k in data and (not isinstance(data[k], (int, float)) or data[k] <= 0):
            raise ValueError(f"{k} must be a positive number")
    r = data.get("corner_radius", 0)
    if not isinstance(r, (int, float)) or r < 0:
        raise ValueError("corner_radius must be a number of 0 or more")
    d = DEFAULT
    palette = _mix_palette(d.palette, own)
    dark_palette = _mix_palette(DARK_PALETTE, dark_own) if dark_own is not None else {}
    theme = replace(d, palette=palette, dark_palette=dark_palette,
                    fonts={**d.fonts, **data.get("fonts", {})}, styles={**d.styles, **data.get("styles", {})},
                    **{k: data[k] for k in CONSTANTS + ("corner_radius",) if k in data})
    fields = set(theme.values()) | set(known("palette"))
    for k, v in data.get("styles", {}).items():
        parts = [p for p in string.Formatter().parse(v) if p[1] is not None]
        if any(spec or conv for _, _, spec, conv in parts):
            raise ValueError(f"placeholder in style {k} takes no format spec")
        check(f"placeholder in style {k}:", {f for _, f, _, _ in parts}, sorted(fields))
    return theme
