# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Deterministic SVG from a scene; PNG and PDF from the SVG with cairosvg."""
from __future__ import annotations

import hashlib
import html as _html
from itertools import groupby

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


HIT_CSS = ".mg .mg-hit{fill:none;stroke:transparent;stroke-width:10}\n"
REF_CSS = (".mg a.mg-ref{cursor:pointer}\n"
           ".mg a.mg-ref:is(:hover,.mg-hover) :is(path,polyline,polygon,rect,circle):not(.halo,.gap,.mg-hit)"
           "{stroke-width:2.5}\n.mg a.mg-ref:is(:hover,.mg-hover) text:not(.halo){text-decoration:underline}\n")


def body(scene, refs):
    """Primitives; each run of one statement in <g data-id data-refs>, a linked one in <a class="mg-ref">.
    A connection with refs gets an invisible wide stroke (mg-hit) along its line as its hit area."""
    out, hit, seen = [], False, set()
    for line, run in groupby(scene.items, key=lambda p: p.line):
        s = "".join(prim(p) for p in run)
        u = scene.units.get(line)
        if u is None:
            out.append(s)
            continue
        r = " ".join(u.refs)
        g = f'<g data-id="{esc(u.id)}"' + (f' data-refs="{esc(r)}">' if r else ">")
        wire = next((w for w in scene.lines if w.line == line), None) if r and line not in seen else None
        if wire:
            g, hit = g + f'<polyline points="{pts(wire.pts)}" class="mg-hit"/>', True
        seen.add(line)
        g += s + "</g>"
        if u.id in refs:
            g = f'<a href="{esc(refs[u.id])}" class="mg-ref"><title>{esc(r)}</title>{g}</a>'
        out.append(g)
    return "".join(out), hit


def render(scene, theme, html=False, links=None, refs=None):
    """html: scales to the page width and leaves the background to the page when it is the default.
    links: {detail= file as written in the source: href} of the elements that link to it.
    refs: {element id: href} of the elements, groups and connections that link by their references."""
    x0, y0, w, h = viewbox(scene, theme)
    items, hit = body(scene, refs or {})
    areas = "".join(link(s, links[s.link]) for s in scene.elements if s.link in (links or {}))
    used = classes(scene.items)
    if html:
        tag = f"mg-{hashlib.sha1(theme.css(True, used).encode()).hexdigest()[:8]}"
        cls, style = f"mg {tag}", theme.css(True, used, f".{tag}")
    else:
        cls, style = "mg", theme.css(False, used)
    size = (f'style="width:100%;max-width:{w:.0f}px;height:auto;display:block;margin:0 auto"'
            if html else f'width="{w:.0f}" height="{h:.0f}"')
    bg_fill = "var(--mg-bg)" if theme.uses_vars(html) else esc(theme.palette["bg"])
    bg = "" if html and theme.palette["bg"] == PALETTE["bg"] else (
        f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{w:.0f}" height="{h:.0f}" fill="{bg_fill}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="{cls}" viewBox="{x0:.0f} {y0:.0f} {w:.0f} {h:.0f}" '
            f'{size} role="img" aria-label="{esc(scene.title)}"><style>\n{style}'
            f'{LINK_CSS if areas else ""}{HIT_CSS if hit else ""}{REF_CSS if refs else ""}</style>{bg}{items}'
            f'{areas}</svg>\n')


def _cairosvg():
    try:
        import cairosvg
    except ImportError as e:
        raise RuntimeError("PNG and PDF output need cairosvg and libcairo: "
                           "pip install 'mgram[png]'") from e
    except OSError as e:
        raise RuntimeError(f"cairosvg cannot load libcairo: {e}") from e
    return cairosvg


def png(svg, path=None, scale=1.5, bg="white"):
    return _cairosvg().svg2png(bytestring=svg.encode(), write_to=path, scale=scale, background_color=bg)


def pdf(svg, path=None):
    return _cairosvg().svg2pdf(bytestring=svg.encode(), write_to=path)
