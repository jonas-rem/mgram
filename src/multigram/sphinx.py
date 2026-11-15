"""Sphinx extension: multigram diagrams rendered at build time.

  .. multigram:: path/to/diagram.mgram    path relative to the document; or the source as content
     :caption: the claim of the figure (inline markup allowed)
     :name: label for :ref:
     :size: small, medium, large or tall; overrides the size statement of the source
     :align: left, center or right
     :theme: default, dark or a .toml theme file relative to the document; overrides multigram_theme

  .. multigram-catalog:: TYPE            all element kinds of a diagram type
     :caption: / :name: / :align: / :theme: as above

conf.py: multigram_theme, a multigram.Theme, a built-in name or a .toml file relative to the conf
directory (default: the default theme).

HTML gets inline SVG; an element with detail=<file> links to the figure that includes that file.
LaTeX gets a PDF made with cairosvg. Other builders get the caption only. Each finding and each
syntax error is a warning at the line of the source, so sphinx-build -W fails on it.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from docutils import nodes
from docutils.parsers.rst import directives
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective
from sphinx.util.nodes import make_id

import multigram
from multigram.dsl import SIZES
from multigram.svg import esc, pdf, viewbox
from multigram.theme import THEMES

logger = logging.getLogger(__name__)

# A diagram wider than the column shrinks with it down to this scale, then the column scrolls.
MIN_SCALE = 0.9


class multigram_node(nodes.General, nodes.Element):
    pass


def align(arg):
    return directives.choice(arg, ("left", "center", "right"))


class MultigramDirective(SphinxDirective):
    optional_arguments = 1
    final_argument_whitespace = True
    has_content = True
    option_spec = {"caption": directives.unchanged, "name": directives.unchanged, "align": align,
                   "size": lambda a: directives.choice(a, SIZES), "theme": directives.unchanged_required}

    def run(self):
        self.path = None
        try:
            text = self.source()
        except (OSError, ValueError) as e:
            logger.warning(f"{self.name}: {e}", location=self.get_location())
            return []
        try:
            d = self.diagram(text)
        except multigram.MultigramError as e:
            logger.warning(f"error: {e.message}", location=self.where(e.line or 1), type="multigram")
            return []
        for f in d.findings:
            fix = f"; fix: {f.fix}" if f.fix else ""
            logger.warning(f"{f.check}: {f.message}{fix}", location=self.where(f.line), type="multigram",
                           subtype=f.check)
        return [self.figure(d)]

    def source(self):
        if not self.arguments:
            return "\n".join(self.content)
        if self.content:
            raise ValueError("give a file or content, not both")
        rel, path = self.env.relfn2path(self.arguments[0])
        self.env.note_dependency(rel)
        self.path = Path(path).resolve()
        return self.path.read_text(encoding="utf-8")

    def where(self, line):
        """Location of a line of the diagram source: in the file, or in the directive content."""
        return f"{self.path}:{line}" if self.path else (self.env.docname, self.content_offset + line)

    def base(self):
        """Directory that detail= files are relative to."""
        return self.path.parent if self.path else Path(self.env.doc2path(self.env.docname)).parent

    def title(self):
        caption = re.sub(r"`+", "", self.options.get("caption", ""))
        return caption or (self.path.stem if self.path else "diagram")

    def theme(self):
        """The theme of the option or of conf.py; a file is a dependency of the document."""
        value = self.options.get("theme", self.config.multigram_theme)
        if isinstance(value, (str, Path)) and value not in THEMES:
            value = Path(self.env.doc2path(self.env.docname)).parent / value
            self.env.note_dependency(str(value))
        return multigram.load_theme(value)

    def diagram(self, text):
        model = multigram.parse(text)
        model.size = self.options.get("size", model.size)
        return multigram.build(model, self.theme(), self.title(), self.base())

    def figure(self, d):
        _, _, w, _ = viewbox(d.scene, d.theme)
        node = multigram_node(svg=d.svg_inline, standalone=d.svg, width=w, alt=self.title(), links=[])
        for s in d.scene.elements:
            if s.link:
                node["links"].append((s.box, str((self.base() / s.link).resolve()), s.link, self.where(s.line)))
        if node["links"]:
            linkers(self.env).add(self.env.docname)
        fig = nodes.figure("", node, classes=["multigram"])
        if "align" in self.options:
            fig["align"] = self.options["align"]
        caption = self.options.get("caption")
        if caption:
            inl, msgs = self.state.inline_text(caption, self.lineno)
            fig += nodes.caption(caption, "", *inl)
            fig += msgs
        self.add_name(fig)
        if not fig["ids"]:
            stem = self.path.stem if self.path else "-".join(self.arguments) or "diagram"
            fig["ids"].append(make_id(self.env, self.state.document, "multigram", stem))
        if self.path:
            figures(self.env).setdefault(str(self.path), (self.env.docname, fig["ids"][0]))
        return fig


class CatalogDirective(MultigramDirective):
    required_arguments = 1
    optional_arguments = 0
    has_content = False
    option_spec = {k: v for k, v in MultigramDirective.option_spec.items() if k != "size"}

    def source(self):
        return ""

    def where(self, line):
        return self.get_location()

    def title(self):
        return self.options.get("caption") or f"{self.arguments[0]} catalog"

    def diagram(self, text):
        return multigram.catalog(self.arguments[0], self.theme())


# Detail links: each figure of a file is a target; resolved after all documents are read.

def figures(env):
    """Source file (absolute) -> (docname, figure id) of the first figure that includes it."""
    if not hasattr(env, "multigram_figures"):
        env.multigram_figures = {}
    return env.multigram_figures


def linkers(env):
    """Documents with a diagram that has detail links."""
    if not hasattr(env, "multigram_linkers"):
        env.multigram_linkers = set()
    return env.multigram_linkers


def purge(app, env, docname):
    env.multigram_figures = {k: v for k, v in figures(env).items() if v[0] != docname}
    linkers(env).discard(docname)


def merge(app, env, docnames, other):
    for k, v in figures(other).items():
        if k not in figures(env) or v[0] < figures(env)[k][0]:
            figures(env)[k] = v
    linkers(env).update(linkers(other))


def outdated(app, env, added, changed, removed):
    """A link target can appear or vanish in any document."""
    return sorted(linkers(env)) if added or changed or removed else []


def resolve(app, doctree, docname):
    fmt = app.builder.format
    for node in list(doctree.findall(multigram_node)):
        if fmt == "latex":
            continue
        if fmt != "html":
            node.replace_self(nodes.paragraph(text=f"[diagram: {node['alt']}]"))
            continue
        node["hrefs"] = []
        for box, target, rel, where in node["links"]:
            hit = figures(app.env).get(target)
            if hit is None:
                logger.warning(f"detail: '{rel}' is not included by any multigram directive, so it cannot "
                               f"be linked; fix: include it in a document", location=where,
                               type="multigram", subtype="detail")
                continue
            uri = app.builder.get_relative_uri(docname, hit[0])
            node["hrefs"].append((box, f"{uri}#{hit[1]}", rel))


LINK_CSS = "<style>.mg .mg-link{fill:currentColor;fill-opacity:0}.mg a:hover .mg-link{fill-opacity:.1}</style>"


def overlay(hrefs):
    """A transparent link area over each element with a detail diagram."""
    links = "".join(f'<a href="{esc(href)}"><title>detail: {esc(rel)}</title><rect x="{b[0]:g}" y="{b[1]:g}" '
                    f'width="{b[2] - b[0]:g}" height="{b[3] - b[1]:g}" class="mg-link"/></a>'
                    for b, href, rel in hrefs)
    return LINK_CSS + links


def html_visit(self, node):
    svg = node["svg"]
    if node.get("hrefs"):
        head, tail = svg.rsplit("</svg>", 1)
        svg = head + overlay(node["hrefs"]) + "</svg>" + tail
    self.body.append(f'<div class="multigram" style="overflow-x:auto">'
                     f'<div style="min-width:{node["width"] * MIN_SCALE:.0f}px">{svg}</div></div>')
    raise nodes.SkipNode


def latex_visit(self, node):
    svg = node["standalone"].encode()
    name = f"multigram-{hashlib.sha1(svg).hexdigest()[:12]}.pdf"
    out = Path(self.builder.outdir) / name
    if not out.exists():
        pdf(node["standalone"], str(out))
    self.body.append(f"\n\\sphinxincludegraphics{{{name}}}\n")
    raise nodes.SkipNode


def config_inited(app, config):
    """A theme file in conf.py is relative to the conf directory."""
    value = config.multigram_theme
    if isinstance(value, (str, Path)) and value not in THEMES:
        config.multigram_theme = str(Path(app.confdir) / value)


def setup(app):
    app.add_node(multigram_node, html=(html_visit, None), latex=(latex_visit, None))
    app.add_directive("multigram", MultigramDirective)
    app.add_directive("multigram-catalog", CatalogDirective)
    app.add_config_value("multigram_theme", None, "env")
    app.connect("config-inited", config_inited)
    app.connect("env-purge-doc", purge)
    app.connect("env-merge-info", merge)
    app.connect("env-get-outdated", outdated)
    app.connect("doctree-resolved", resolve)
    return {"version": "0.1", "env_version": 1, "parallel_read_safe": True, "parallel_write_safe": True}
