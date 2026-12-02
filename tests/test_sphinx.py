# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import io
import os
from pathlib import Path

import pytest

pytest.importorskip("sphinx")
from sphinx.testing.util import SphinxTestApp  # noqa: E402
from sphinx.util.console import strip_colors  # noqa: E402

ROOT = Path(__file__).parent.parent

OK = "dfd\nexternal a : A\nprocess p : P\nflow a -> p : data\nflow p -> a : reply\n"


def build(src, out, builder="html", strict=False):
    """Build the project in src into out/<builder>; return the warnings as text."""
    warnings = io.StringIO()
    app = SphinxTestApp(builder, srcdir=src, builddir=out, freshenv=True, warning=warnings,
                        exception_on_warning=strict)
    try:
        app.build()
    finally:
        app.cleanup()
    return strip_colors(warnings.getvalue())


def project(tmp_path, files):
    src = tmp_path / "src"
    src.mkdir()
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\n')
    for name, text in files.items():
        (src / name).write_text(text)
    return src


def test_showcase(tmp_path):
    build(ROOT / "docs", tmp_path, strict=True)
    pages = [p.relative_to(ROOT / "docs").with_suffix(".html") for p in (ROOT / "docs").rglob("*.rst")]
    for page in pages:
        html = (tmp_path / "html" / page).read_text()
        if "types" in page.parts:
            assert '<svg xmlns="http://www.w3.org/2000/svg" class="mg mg-' in html, page
    assert 'href="#mgram-sensor_node"' in (tmp_path / "html/types/dfd.html").read_text()


def test_file_and_inline(tmp_path):
    src = project(tmp_path, {"d.mgram": OK, "index.rst": (
        "T\n=\n\n.. mgram:: d.mgram\n   :caption: A file.\n   :name: fig-d\n   :size: small\n\n"
        ".. mgram::\n\n" + "".join(f"   {line}\n" for line in OK.splitlines()))})
    assert build(src, tmp_path / "out") == ""
    html = (tmp_path / "out/html/index.html").read_text()
    assert html.count('class="mg mg-') == 2
    assert 'id="fig-d"' in html and "A file." in html


def test_finding_is_warning_at_source_line(tmp_path):
    src = project(tmp_path, {"d.mgram": "dfd\nexternal a : A\nprocess p : P\nflow a -> p\n",
                             "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    w = build(src, tmp_path / "out")
    assert f"{src / 'd.mgram'}:4:" in w and "flow-label" in w


def test_inline_finding_has_document_line(tmp_path):
    src = project(tmp_path, {"index.rst": "T\n=\n\n.. mgram::\n\n   dfd\n   external a : A\n"})
    w = build(src, tmp_path / "out")
    assert f"{src / 'index.rst'}:7:" in w and "unconnected" in w


def test_syntax_error_is_warning(tmp_path):
    src = project(tmp_path, {"d.mgram": "dfd\nexternal a : A\nbogus x\n",
                             "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    w = build(src, tmp_path / "out")
    assert f"{src / 'd.mgram'}:3: WARNING: error:" in w


def test_strict_build_fails_on_finding(tmp_path):
    src = project(tmp_path, {"index.rst": "T\n=\n\n.. mgram::\n\n   dfd\n   external a : A\n"})
    with pytest.raises(Exception):
        build(src, tmp_path / "out", strict=True)


DETAIL = "dfd\nexternal a : A\nmultiprocess p detail=sub.mgram : P\nflow a -> p : data\nflow p -> a : reply\n"


def test_detail_links_across_documents(tmp_path):
    src = project(tmp_path, {"top.mgram": DETAIL, "sub.mgram": OK,
                             "index.rst": "T\n=\n\n.. toctree::\n\n   sub\n\n.. mgram:: top.mgram\n",
                             "sub.rst": "S\n=\n\n.. mgram:: sub.mgram\n   :name: fig-sub\n"})
    assert build(src, tmp_path / "out") == ""
    html = (tmp_path / "out/html/index.html").read_text()
    assert '<a href="sub.html#fig-sub"><title>detail: sub.mgram</title>' in html


def test_detail_links_to_the_figure_without_overrides(tmp_path):
    src = project(tmp_path, {"top.mgram": DETAIL, "sub.mgram": OK,
                             "index.rst": "T\n=\n\n.. toctree::\n\n   sub\n\n.. mgram:: top.mgram\n\n"
                                          ".. mgram:: sub.mgram\n   :name: fig-themed\n   :theme: t.toml\n",
                             "t.toml": '[palette]\nfg = "#000001"\n',
                             "sub.rst": "S\n=\n\n.. mgram:: sub.mgram\n   :name: fig-sub\n"})
    assert build(src, tmp_path / "out") == ""
    assert '<a href="sub.html#fig-sub">' in (tmp_path / "out/html/index.html").read_text()


def test_wide_figure_scrolls_with_a_shadow(tmp_path):
    src = project(tmp_path, {"d.mgram": OK, "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    build(src, tmp_path / "out")
    html = (tmp_path / "out/html/index.html").read_text()
    assert 'style="overflow-x:auto;background:linear-gradient' in html


def test_frame_with_caption_in_theme_colours(tmp_path):
    src = project(tmp_path, {"d.mgram": OK, "index.rst": "T\n=\n\n.. mgram:: d.mgram\n   :caption: Claim\n"})
    build(src, tmp_path / "out")
    html = (tmp_path / "out/html/index.html").read_text()
    assert 'class="mgram mg-frame' in html and "_static/mgram.css" in html
    assert "border: 1px solid #B4B6B8" in (tmp_path / "out/html/_static/mgram.css").read_text()
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_frame = False\n')
    build(src, tmp_path / "off")
    html = (tmp_path / "off/html/index.html").read_text()
    css = (tmp_path / "off/html/_static/mgram.css").read_text()
    assert "mg-frame" not in html and "mg-frame" not in css
    assert 'html[data-theme="dark"] .mg' in css


def test_min_scale_config(tmp_path):
    src = project(tmp_path, {"d.mgram": OK, "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    build(src, tmp_path / "default")
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_min_scale = 0.75\n')
    build(src, tmp_path / "scaled")
    import re
    w_def = int(re.search(r"min-width:(\d+)px", (tmp_path / "default/html/index.html").read_text()).group(1))
    w_low = int(re.search(r"min-width:(\d+)px", (tmp_path / "scaled/html/index.html").read_text()).group(1))
    assert w_low < w_def
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_min_scale = 0\n')
    build(src, tmp_path / "zero")
    assert "min-width:0px" in (tmp_path / "zero/html/index.html").read_text()
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_min_scale = 1.5\n')
    with pytest.raises(Exception, match="mgram_min_scale"):
        build(src, tmp_path / "bad")


def test_dark_mode_css_and_custom_dark_palette(tmp_path):
    src = project(tmp_path, {"d.mgram": OK,
                             "t.toml": '[palette]\nfg = "#222222"\n[palette.dark]\nfg = "#FAFAFA"\nbg = "#111111"\n',
                             "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    build(src, tmp_path / "def")
    html = (tmp_path / "def/html/index.html").read_text()
    css = (tmp_path / "def/html/_static/mgram.css").read_text()
    assert "--mg-fg:#3B3B3B" in html and "var(--mg-fg)" in html
    assert 'html[data-theme="dark"] .mg' in css and 'body[data-theme="dark"] .mg' in css and "html.dark .mg" in css
    assert "@media (prefers-color-scheme:dark)" in css and 'body[data-theme="auto"] .mg' in css and ":not(" not in css and "--mg-fg:#E2E4E9" in css
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_theme = "t.toml"\n')
    build(src, tmp_path / "custom")
    custom_css = (tmp_path / "custom/html/_static/mgram.css").read_text()
    custom_html = (tmp_path / "custom/html/index.html").read_text()
    assert "--mg-fg:#FAFAFA" in custom_css and "--mg-bg:#111111" in custom_css
    assert "--mg-fg:#222222" in custom_html and "--mg-fg:#FAFAFA" in custom_html


def test_detail_not_included_warns(tmp_path):
    src = project(tmp_path, {"top.mgram": DETAIL, "sub.mgram": OK,
                             "index.rst": "T\n=\n\n.. mgram:: top.mgram\n"})
    w = build(src, tmp_path / "out")
    assert f"{src / 'top.mgram'}:3:" in w and "'sub.mgram' is not included" in w
    assert "<title>detail:" not in (tmp_path / "out/html/index.html").read_text()


def test_catalog(tmp_path):
    src = project(tmp_path, {"index.rst": "T\n=\n\n.. mgram-catalog:: dfd\n   :caption: Kinds.\n"})
    assert build(src, tmp_path / "out") == ""
    html = (tmp_path / "out/html/index.html").read_text()
    assert 'class="mg mg-' in html and "multiprocess" in html


def test_unknown_catalog_type_warns(tmp_path):
    src = project(tmp_path, {"index.rst": "T\n=\n\n.. mgram-catalog:: nope\n"})
    assert "unknown diagram type 'nope'" in build(src, tmp_path / "out")


def test_latex_writes_pdf(tmp_path):
    pytest.importorskip("cairosvg")
    src = project(tmp_path, {"d.mgram": OK, "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nlatex_documents = '
                                 '[("index", "t.tex", "T", "A", "howto")]\n')
    assert build(src, tmp_path / "out", "latex") == ""
    pdfs = list((tmp_path / "out/latex").glob("mgram-*.pdf"))
    assert len(pdfs) == 1 and pdfs[0].name in (tmp_path / "out/latex/t.tex").read_text()


def test_text_builder_fallback(tmp_path):
    src = project(tmp_path, {"d.mgram": OK, "index.rst": "T\n=\n\n.. mgram:: d.mgram\n"})
    assert build(src, tmp_path / "out", "text") == ""
    assert "[diagram: d]" in (tmp_path / "out/text/index.txt").read_text()


def reread(src, out):
    """Build incrementally; return the documents that were read."""
    app = SphinxTestApp("html", srcdir=src, builddir=out, freshenv=False, warning=io.StringIO())
    read = set()
    app.connect("env-before-read-docs", lambda app, env, docs: read.update(docs))
    try:
        app.build()
    finally:
        app.cleanup()
    return read


def touch(path, text):
    path.write_text(text)
    t = path.stat().st_mtime + 10
    os.utime(path, (t, t))


INCREMENTAL = {"d.mgram": OK, "t.toml": '[palette]\nfg = "#000001"\n',
               "index.rst": "T\n=\n\n.. toctree::\n\n   themed\n   plain\n\n.. mgram:: d.mgram\n",
               "themed.rst": "S\n=\n\n.. mgram-catalog:: dfd\n   :theme: t.toml\n",
               "plain.rst": "P\n=\n\nNo diagram.\n"}


def test_incremental_build_without_change_reads_nothing(tmp_path):
    src = project(tmp_path, INCREMENTAL)
    reread(src, tmp_path / "out")
    assert reread(src, tmp_path / "out") == set()


def test_renderer_change_rereads_documents_with_a_diagram(tmp_path, monkeypatch):
    src = project(tmp_path, INCREMENTAL)
    reread(src, tmp_path / "out")
    monkeypatch.setattr("mgram.sphinx.fingerprint", lambda: "changed")
    assert reread(src, tmp_path / "out") == {"index", "themed"}
    assert reread(src, tmp_path / "out") == set()


def test_theme_file_change_rereads_its_documents(tmp_path):
    src = project(tmp_path, INCREMENTAL)
    reread(src, tmp_path / "out")
    touch(src / "t.toml", '[palette]\nfg = "#000002"\n')
    assert reread(src, tmp_path / "out") == {"themed"}


def test_conf_theme_file_change_rereads_documents_with_a_diagram(tmp_path):
    src = project(tmp_path, INCREMENTAL)
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_theme = "t.toml"\n')
    reread(src, tmp_path / "out")
    touch(src / "t.toml", '[palette]\nfg = "#000002"\n')
    assert reread(src, tmp_path / "out") == {"index", "themed"}


def test_mgram_change_rereads_its_document(tmp_path):
    src = project(tmp_path, INCREMENTAL)
    reread(src, tmp_path / "out")
    touch(src / "d.mgram", OK + "process q : Q\nflow p -> q : more\n")
    assert reread(src, tmp_path / "out") == {"index"}


def test_ref_resolver_links_elements(tmp_path):
    src = project(tmp_path, {"index.rst": "T\n=\n\n.. mgram::\n\n   dfd\n   external a ref=NOPE,USR : A\n"
                                          "   process p : P\n   flow a -> p ref=FLW : data\n   flow p -> a : reply\n"})
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\n'
                                 'def resolve(app, doc, ref):\n'
                                 '    return {"USR": "u.html", "FLW": "f.html#flw"}.get(ref)\n'
                                 'mgram_ref_resolver = resolve\n')
    assert build(src, tmp_path / "out") == ""
    html = (tmp_path / "out/html/index.html").read_text()
    assert '<a href="u.html" class="mg-ref"><title>NOPE USR</title><g data-id="a"' in html
    assert '<a href="f.html#flw" class="mg-ref"><title>FLW</title>' in html
    assert 'class="mg-hit"' in html and "mg-hover" in html
