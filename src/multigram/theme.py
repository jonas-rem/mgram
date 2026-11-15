"""Default theme: style classes to CSS, plus the layout and check constants."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .geometry import num

PALETTE = dict(fg="#3B3B3B", muted="#5C5F62", bg="#FFFFFF", surface="#F6F6F4", line="#B4B6B8")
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
}

SIZES = {"small": (360, 300), "medium": (720, 540), "large": (1100, 720), "tall": (720, 1000)}

# heads other than the filled arrow, which takes the class arrow-<kind>; a type that uses them adds these
HEAD_STYLES = {"head-open": "fill:none;stroke:{fg};stroke-width:1.3;stroke-linejoin:miter",
               "head-hollow": "fill:{bg};stroke:{fg};stroke-width:1.3;stroke-linejoin:miter",
               "head-filled": "fill:{fg};stroke:{fg};stroke-width:1.3;stroke-linejoin:miter"}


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
        return replace(self, palette={**dtype.palette, **self.palette}, styles={**self.styles, **{
            k: v for k, v in dtype.styles.items() if k not in self.styles}})

    def css(self, html=False):
        values = dict(self.palette, sans=self.fonts["html" if html else "file"], font_size=num(self.font_size),
                      small_size=num(self.small_size), big_size=num(self.big_size))
        return "".join(f".mg .{k}{{{v.format(**values)}}}\n" for k, v in self.styles.items())


DEFAULT = Theme()
