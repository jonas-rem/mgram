"""Deterministic SVG from a scene; PNG and PDF from the SVG with cairosvg."""
from __future__ import annotations

import html as _html

from . import scene as sc
from .geometry import num as f
from .theme import PALETTE


def esc(s):
    return _html.escape(s, quote=True)


def pts(p):
    return " ".join(f"{f(x)},{f(y)}" for x, y in p)


def prim(p):
    if isinstance(p, sc.Rect):
        ry = p.rx if p.ry is None else p.ry
        return (f'<rect x="{f(p.x0)}" y="{f(p.y0)}" width="{f(p.x1 - p.x0)}" height="{f(p.y1 - p.y0)}" '
                f'rx="{f(p.rx)}" ry="{f(ry)}" class="{p.cls}"/>')
    if isinstance(p, sc.Circle):
        return f'<circle cx="{f(p.x)}" cy="{f(p.y)}" r="{f(p.r)}" class="{p.cls}"/>'
    if isinstance(p, sc.Polyline):
        return f'<polyline points="{pts(p.pts)}" class="{p.cls}"/>'
    if isinstance(p, sc.Polygon):
        return f'<polygon points="{pts(p.pts)}" class="{p.cls}"/>'
    if isinstance(p, sc.Path):
        return f'<path d="{p.d}" class="{p.cls}"/>'
    if isinstance(p, sc.Text):
        return (f'<text x="{f(p.x)}" y="{f(p.y)}" text-anchor="{p.anchor}" class="{p.cls}">'
                f'{esc(p.text)}</text>')
    if isinstance(p, sc.Group):
        tr = f"translate({f(p.x)} {f(p.y)})" + (f" rotate({p.rot})" if p.rot else "") \
            + (" scale(-1 1)" if p.mirror else "")
        return f'<g transform="{tr}">{"".join(prim(q) for q in p.items)}</g>'
    raise TypeError(f"unknown primitive {type(p).__name__}")


def viewbox(scene, theme):
    x0, y0, x1, y1 = scene.bounds()
    return x0 - theme.pad, y0 - theme.pad, x1 - x0 + 2 * theme.pad, y1 - y0 + 2 * theme.pad


def classes(items):
    """Style classes that the primitives use."""
    out = set()
    for p in items:
        out |= classes(p.items) if isinstance(p, sc.Group) else set(p.cls.split())
    return out


LINK_CSS = ".mg .mg-link{fill:currentColor;fill-opacity:0}\n.mg a:hover .mg-link{fill-opacity:.1}\n"


def link(s, href):
    """A transparent link area over element s, which has a detail diagram."""
    x0, y0, x1, y1 = s.box
    return (f'<a href="{esc(href)}"><title>detail: {esc(s.link)}</title><rect x="{f(x0)}" y="{f(y0)}" '
            f'width="{f(x1 - x0)}" height="{f(y1 - y0)}" class="mg-link"/></a>')


def render(scene, theme, html=False, links=None):
    """html: scales to the page width and leaves the background to the page when it is the default.
    links: {detail= file as written in the source: href} of the elements that link to it."""
    x0, y0, w, h = viewbox(scene, theme)
    areas = "".join(link(s, links[s.link]) for s in scene.elements if s.link in (links or {}))
    size = (f'style="width:100%;max-width:{w:.0f}px;height:auto;display:block;margin:0 auto"'
            if html else f'width="{w:.0f}" height="{h:.0f}"')
    bg = "" if html and theme.palette["bg"] == PALETTE["bg"] else (
        f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{w:.0f}" height="{h:.0f}" fill="{theme.palette["bg"]}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="mg" viewBox="{x0:.0f} {y0:.0f} {w:.0f} {h:.0f}" '
            f'{size} role="img" aria-label="{esc(scene.title)}"><style>\n{theme.css(html, classes(scene.items))}'
            f'{LINK_CSS if areas else ""}</style>{bg}{"".join(prim(p) for p in scene.items)}{areas}</svg>\n')


def _cairosvg():
    try:
        import cairosvg
    except ImportError as e:
        raise RuntimeError("PNG and PDF output need cairosvg and libcairo: "
                           "pip install 'multigram[png]'") from e
    except OSError as e:
        raise RuntimeError(f"cairosvg cannot load libcairo: {e}") from e
    return cairosvg


def png(svg, path=None, scale=1.5, bg="white"):
    return _cairosvg().svg2png(bytestring=svg.encode(), write_to=path, scale=scale, background_color=bg)


def pdf(svg, path=None):
    return _cairosvg().svg2pdf(bytestring=svg.encode(), write_to=path)
