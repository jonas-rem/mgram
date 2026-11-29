# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Sphinx extension: mgram diagrams rendered at build time.

  .. mgram:: path/to/diagram.mgram    path relative to the document; or the source as content
     :caption: the claim of the figure (inline markup allowed)
     :name: label for :ref:
     :size: small, medium, large or tall; overrides the size statement of the source
     :align: left, center or right
     :theme: a .toml theme file relative to the document; overrides mgram_theme

  .. mgram-catalog:: TYPE            all element kinds of a diagram type
     :caption: / :name: / :align: / :theme: as above

conf.py: mgram_theme, a mgram.Theme or a .toml file relative to the conf
directory (default: the default theme). mgram_frame (default True): HTML draws each figure in a
frame with the caption in a bar below it, in the colours of mgram_theme. mgram_min_scale (default
0.9): minimum scale factor (0 to 1) before a wide HTML diagram scrolls horizontally instead of
shrinking further. mgram_ref_resolver, a callable (app, fromdocname, ref) ->
URL or None: an element, group or connection links to the URL of its first reference (ref=) that
resolves, with a tooltip of all its references.

HTML gets inline SVG; an element with detail=<file> links to the figure that includes that file: of
several, the first one without :size: and :theme:, then the first by docname and line. A figure
wider than the column scrolls, with a shadow at the edge that hides content. LaTeX gets a PDF made
with cairosvg. Other builders get the title in brackets. Each finding and each syntax error is a
warning at the line of the source, so sphinx-build -W fails on it.
"""
from __future__ import annotations

import functools
import hashlib
import re
from pathlib import Path

from docutils import nodes
from docutils.parsers.rst import directives
from sphinx.errors import ConfigError
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective
from sphinx.util.nodes import make_id

import mgram
from mgram.dsl import SIZES
from mgram.svg import pdf, render, viewbox
from mgram.theme import DARK_PALETTE, dark_rules, dark_vars

logger = logging.getLogger(__name__)

# A diagram wider than the column shrinks with it down to this scale, then the column scrolls.
MIN_SCALE = 0.9
# Shadows at the edges that hide content; the covers move with the content and hide them at its ends.
SCROLL = ("overflow-x:auto;background:"
          "linear-gradient(to right,Canvas 30%,transparent) left center/2em 100% no-repeat local,"
          "linear-gradient(to left,Canvas 30%,transparent) right center/2em 100% no-repeat local,"
          "radial-gradient(farthest-side at 0 50%,rgba(0,0,0,.25),transparent) left center/1em 100% no-repeat,"
          "radial-gradient(farthest-side at 100% 50%,rgba(0,0,0,.25),transparent) right center/1em 100% no-repeat")


class mgram_node(nodes.General, nodes.Element):
    pass


def align(arg):
    return directives.choice(arg, ("left", "center", "right"))


class MgramDirective(SphinxDirective):
    optional_arguments = 1
    final_argument_whitespace = True
    has_content = True
    option_spec = {"caption": directives.unchanged, "name": directives.unchanged, "align": align,
                   "size": lambda a: directives.choice(a, SIZES), "theme": directives.unchanged_required}

    def run(self):
        self.path = None
        diagrams(self.env).add(self.env.docname)
        try:
            text = self.source()
        except (OSError, ValueError) as e:
            logger.warning(f"{self.name}: {e}", location=self.get_location())
            return []
        try:
            d = self.diagram(text)
        except mgram.MgramError as e:
            logger.warning(f"error: {e.message}", location=self.where(e.line or 1), type="mgram")
            return []
        for f in d.findings:
            fix = f"; fix: {f.fix}" if f.fix else ""
            logger.warning(f"{f.check}: {f.message}{fix}", location=self.where(f.line), type="mgram",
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
        value = self.options.get("theme", self.config.mgram_theme)
        if isinstance(value, (str, Path)) and value != "default":
            value = Path(self.env.doc2path(self.env.docname)).parent / value
            self.env.note_dependency(str(value))
        return mgram.load_theme(value)

    def diagram(self, text):
        return mgram.render(text, self.theme(), self.title(), self.base(), self.options.get("size"))

    def figure(self, d):
        _, _, w, _ = viewbox(d.scene, d.theme)
        node = mgram_node(scene=d.scene, theme=d.theme, width=w, alt=self.title(), links=[])
        for s in d.scene.elements:
            if s.link:
                node["links"].append((s.link, str((self.base() / s.link).resolve()), self.where(s.line)))
        if node["links"]:
            linkers(self.env).add(self.env.docname)
        fig = nodes.figure("", node, classes=["mgram", "mg-frame"] if self.config.mgram_frame else ["mgram"])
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
            fig["ids"].append(make_id(self.env, self.state.document, "mgram", stem))
        if self.path:
            override = bool({"size", "theme"} & set(self.options))
            figures(self.env).setdefault(str(self.path), []).append(
                (override, self.env.docname, self.lineno, fig["ids"][0]))
        return fig


class CatalogDirective(MgramDirective):
    required_arguments = 1
    optional_arguments = 0
    has_content = False
    option_spec = {k: v for k, v in MgramDirective.option_spec.items() if k != "size"}

    def source(self):
        return ""

    def where(self, line):
        return self.get_location()

    def title(self):
        return self.options.get("caption") or f"{self.arguments[0]} catalog"

    def diagram(self, text):
        return mgram.catalog(self.arguments[0], self.theme())


# Detail links: each figure of a file is a target; resolved after all documents are read.

def figures(env):
    """Source file (absolute) -> [(with :size: or :theme:, docname, line, figure id)] of the figures that
    include it; the smallest is the link target."""
    if not hasattr(env, "mgram_figures"):
        env.mgram_figures = {}
    return env.mgram_figures


def linkers(env):
    """Documents with a diagram that has detail links."""
    if not hasattr(env, "mgram_linkers"):
        env.mgram_linkers = set()
    return env.mgram_linkers


def diagrams(env):
    """Documents with a mgram directive."""
    if not hasattr(env, "mgram_docs"):
        env.mgram_docs = set()
    return env.mgram_docs


@functools.cache
def fingerprint():
    """Hash of the package sources: Sphinx does not see a change of the renderer."""
    root = Path(mgram.__file__).parent
    h = hashlib.sha1()
    for f in sorted(root.rglob("*.py")):
        h.update(f.relative_to(root).as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def purge(app, env, docname):
    for v in figures(env).values():
        v[:] = [f for f in v if f[1] != docname]
    linkers(env).discard(docname)
    diagrams(env).discard(docname)


def merge(app, env, docnames, other):
    for k, v in figures(other).items():
        figures(env).setdefault(k, []).extend(f for f in v if f[1] in docnames)
    linkers(env).update(linkers(other))
    diagrams(env).update(diagrams(other))


def outdated(app, env, added, changed, removed):
    """A renderer change outdates every diagram; a link target can appear or vanish in any document."""
    stale = set()
    if getattr(env, "mgram_fingerprint", None) != fingerprint():
        env.mgram_fingerprint = fingerprint()
        stale |= diagrams(env)
    if added or changed or removed:
        stale |= linkers(env)
    return sorted(stale)


def resolve(app, doctree, docname):
    fmt = app.builder.format
    for node in list(doctree.findall(mgram_node)):
        if fmt == "latex":
            continue
        if fmt != "html":
            node.replace_self(nodes.paragraph(text=f"[diagram: {node['alt']}]"))
            continue
        hrefs = {}
        for rel, target, where in node["links"]:
            if not figures(app.env).get(target):
                logger.warning(f"detail: '{rel}' is not included by any mgram directive, so it cannot "
                               f"be linked; fix: include it in a document", location=where,
                               type="mgram", subtype="detail")
                continue
            _, doc, _, fid = min(figures(app.env)[target])
            hrefs[rel] = f"{app.builder.get_relative_uri(docname, doc)}#{fid}"
        refs = ref_links(app, docname, node["scene"])
        node["svg"] = render(node["scene"], node["theme"], html=True, links=hrefs, refs=refs)


def ref_links(app, docname, scene):
    """{unit id: URL of its first reference that the resolver resolves}."""
    fn, out = app.config.mgram_ref_resolver, {}
    for u in scene.units.values() if fn else ():
        url = next(filter(None, (fn(app, docname, r) for r in u.refs)), None)
        if url:
            out[u.id] = url
    return out


# Hovering one part of a linked element (a connection: line and label) highlights all its parts.
HOVER_JS = """document.addEventListener("DOMContentLoaded", () => {
  for (const svg of document.querySelectorAll("svg.mg")) {
    const links = [...svg.querySelectorAll("a.mg-ref")];
    const id = a => a.querySelector(":scope > g").dataset.id;
    for (const a of links) {
      const set = on => links.filter(b => id(b) === id(a)).forEach(b => b.classList.toggle("mg-hover", on));
      a.addEventListener("mouseenter", () => set(true));
      a.addEventListener("mouseleave", () => set(false));
    }
  }
});"""


def html_visit(self, node):
    scale = self.builder.config.mgram_min_scale
    self.body.append(f'<div class="mgram" style="{SCROLL}">'
                     f'<div style="min-width:{node["width"] * scale:.0f}px">{node["svg"]}</div></div>')
    raise nodes.SkipNode


def latex_visit(self, node):
    standalone = render(node["scene"], node["theme"])
    name = f"mgram-{hashlib.sha1(standalone.encode()).hexdigest()[:12]}.pdf"
    out = Path(self.builder.outdir) / name
    if not out.exists():
        pdf(standalone, str(out))
    self.body.append(f"\n\\sphinxincludegraphics{{{name}}}\n")
    raise nodes.SkipNode


FRAME_CSS = """\
figure.mgram.mg-frame {{ border: 1px solid {line}; border-radius: 8px; overflow: hidden; margin: 14px 0 24px; }}
figure.mgram.mg-frame > div.mgram {{ padding: 16px; }}
figure.mgram.mg-frame > figcaption {{ margin: 0; padding: 8px 16px; border-top: 1px solid {line};
  background: {surface}; color: {muted}; font-size: 90%; text-align: left; }}
figure.mgram.mg-frame > figcaption, figure.mgram.mg-frame > figcaption * {{ margin: 0; font-style: normal; }}
"""


def builder_inited(app):
    """Frame and dark-mode CSS in the colours of the conf theme, as a static file of the build."""
    if app.builder.format != "html":
        return
    static = Path(app.doctreedir) / "mgram-static"
    static.mkdir(parents=True, exist_ok=True)
    theme = mgram.load_theme(app.config.mgram_theme)
    dark = theme.dark_palette or DARK_PALETTE
    parts = []
    if app.config.mgram_frame:
        parts += [FRAME_CSS.format(**theme.palette),
                  dark_rules("figure.mgram.mg-frame", f"{dark_vars(dark)};border-color:var(--mg-line)"),
                  dark_rules("figure.mgram.mg-frame > figcaption",
                             "border-top-color:var(--mg-line);background:var(--mg-surface);color:var(--mg-muted)")]
    parts.append(dark_rules(".mg", dark_vars(dark)))
    (static / "mgram.css").write_text("".join(parts), encoding="utf-8")
    app.config.html_static_path.append(str(static))
    app.add_css_file("mgram.css")


def config_inited(app, config):
    """A theme file in conf.py is relative to the conf directory."""
    value = config.mgram_theme
    if isinstance(value, (str, Path)) and value != "default":
        config.mgram_theme = str(Path(app.confdir) / value)
    scale = config.mgram_min_scale
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0 <= scale <= 1:
        raise ConfigError(f"mgram_min_scale must be a number between 0 and 1, not {scale!r}")


def setup(app):
    app.add_node(mgram_node, html=(html_visit, None), latex=(latex_visit, None))
    app.add_directive("mgram", MgramDirective)
    app.add_directive("mgram-catalog", CatalogDirective)
    app.add_config_value("mgram_theme", None, "env")
    app.add_config_value("mgram_frame", True, "env")
    app.add_config_value("mgram_min_scale", MIN_SCALE, "html")
    app.add_config_value("mgram_ref_resolver", None, "")  # a callable cannot be pickled with the env
    app.add_js_file(None, body=HOVER_JS)
    app.connect("config-inited", config_inited)
    app.connect("builder-inited", builder_inited)
    app.connect("env-purge-doc", purge)
    app.connect("env-merge-info", merge)
    app.connect("env-get-outdated", outdated)
    app.connect("doctree-resolved", resolve)
    return {"version": "0.1", "env_version": 3, "parallel_read_safe": True, "parallel_write_safe": True}
