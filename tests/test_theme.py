# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import re
import pytest

import mgram
from mgram import scene as sc
from mgram import theme as th
from mgram.geometry import rounded
from mgram.cli import main
from mgram.svg import classes
from test_golden import EXAMPLES, ROOT

NIGHT = '[palette]\nfg = "#EEEEEE"\nbg = "#101010"\n'
DFD = "dfd\nboundary b : B {\n  external a : A\n}\nprocess p : P\nflow a -> p : data\nflow p -> a : reply\n"


def toml(tmp_path, text):
    path = tmp_path / "t.toml"
    path.write_text(text)
    return path


def test_load_default():
    assert th.load(None) is th.DEFAULT and th.load("default") is th.DEFAULT
    t = th.Theme(font_size=13)
    assert th.load(t) is t


def test_load_file(tmp_path):
    t = th.load(toml(tmp_path, 'font_size = 13\n[palette]\nfg = "#EEEEEE"\nboundary = "#FF8A80"\n'
                               '[fonts]\nhtml = "Inter"\n[styles]\nframe = "fill:none;stroke:{fg}"\n'))
    assert t.font_size == 13 and t.palette["bg"] == th.PALETTE["bg"]
    assert t.palette["fg"] == "#EEEEEE" and t.fonts["html"] == "Inter" and t.fonts["file"] == th.FONTS["file"]
    svg = mgram.render(DFD, theme=t).svg
    assert ".mg .boundary{fill:none;stroke:#FF8A80" in svg and "font-size:13px" in svg
    assert "#000001" in mgram.render(DFD, theme=str(toml(tmp_path, '[palette]\nfg = "#000001"\n'))).svg


@pytest.mark.parametrize("text, msg", [
    ("colour = 1\n", "unknown key colour (valid: palette"),
    ('extends = "default"\n', "unknown key extends"),
    ('[palette]\nfgg = "#000"\n', "unknown palette key fgg (valid: fg, muted"),
    ('[styles]\nframe = "stroke:{nope}"\n', "unknown placeholder in style frame: nope"),
    ('[styles]\nframe = "stroke:{fg:999}"\n', "placeholder in style frame takes no format spec"),
    ('[styles]\nframe = "stroke:{fg!r}"\n', "placeholder in style frame takes no format spec"),
    ('[palette]\nfg = "</style><script>"\n', "the values of palette must not contain '<'"),
    ('[fonts]\nhtml = "a</style>"\n', "the values of fonts must not contain '<'"),
    ('[styles]\nframe = "</style>"\n', "the values of styles must not contain '<'"),
    ("font_size = -1\n", "font_size must be a positive number"),
    ("corner_radius = -1\n", "corner_radius must be a number of 0 or more"),
])
def test_file_errors(tmp_path, text, msg):
    with pytest.raises(mgram.MgramError, match=re.escape(msg)):
        th.load(toml(tmp_path, text))


def test_unknown_theme():
    with pytest.raises(mgram.MgramError, match="theme 'neon'.*give default or a .toml file"):
        th.load("neon")


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_css_only_used_classes(path):
    d = mgram.render(path.read_text(encoding="utf-8"), base=path.parent)
    css = set(re.findall(r"^\.mg \.([\w-]+)\{", d.svg, re.M))
    assert css == classes(d.scene.items) & set(d.theme.styles)


def test_inline_background(tmp_path):
    assert 'fill="#' not in mgram.render(DFD).svg_inline
    night = mgram.render(DFD, theme=toml(tmp_path, NIGHT))
    assert 'fill="#101010"' in night.svg_inline and 'fill="#101010"' in night.svg
    quoted = mgram.render(DFD, theme=toml(tmp_path, '[palette]\nbg = \'white" onload="x\'\n'))
    assert 'fill="white&quot; onload=&quot;x"' in quoted.svg


def test_cli_theme(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text(DFD)
    for args in (["render", str(src)], ["catalog", "dfd"]):
        with pytest.raises(SystemExit) as e:
            main(args + ["--theme", str(toml(tmp_path, NIGHT))])
        assert e.value.code == 0 and "#101010" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        main(["render", str(src), "--theme", str(tmp_path / "none.toml")])
    assert e.value.code == 2 and "mgram: theme" in capsys.readouterr().err


def test_sphinx_theme(tmp_path):
    pytest.importorskip("sphinx")
    from test_sphinx import build, project
    src = project(tmp_path, {"t.toml": '[palette]\nfg = "#000001"\n', "night.toml": NIGHT, "index.rst": (
        "T\n=\n\n.. mgram::\n\n" + "".join(f"   {line}\n" for line in DFD.splitlines())
        + "\n.. mgram-catalog:: dfd\n   :theme: night.toml\n")})
    (src / "conf.py").write_text('extensions = ["mgram.sphinx"]\nmgram_theme = "t.toml"\n')
    assert build(src, tmp_path / "out") == ""
    html = (tmp_path / "out/html/index.html").read_text()
    first, second = html.split("dfd catalog")[0:2]
    assert "#000001" in first and "#101010" not in first and "#101010" in second
    s1, s2 = re.findall(r'class="mg (mg-[0-9a-f]{8})"', html)
    assert s1 != s2
    assert f".{s1} .t{{" in first and f".{s2} .t{{" in second
    assert ".mg .t{" not in html


def test_inline_svg_scopes_css(tmp_path):
    pkt = mgram.render("packet\nfield a bits=8 : A\n").svg_inline
    lay = mgram.render("layers\nlayer : L | rule {\n  cell : C\n}\n").svg_inline
    cmp_ = mgram.render("component\nlayer l : L {\n  component a : A\n}\n").svg_inline
    t1, t2, t3 = (re.search(r'class="mg (mg-[0-9a-f]{8})"', s).group(1) for s in (pkt, lay, cmp_))
    assert len({t1, t2, t3}) == 3
    assert f".{t1} .cell{{" in pkt and f".{t2} .cell{{" in lay
    assert f".{t2} .layer{{" in lay and f".{t3} .layer{{" in cmp_
    assert ".mg .cell{" not in pkt and ".mg .cell{" not in lay and ".mg .layer{" not in cmp_
    assert pkt == mgram.render("packet\nfield a bits=8 : A\n").svg_inline
    night = mgram.render(DFD, theme=toml(tmp_path, NIGHT)).svg_inline
    assert re.search(r'class="mg (mg-[0-9a-f]{8})"', mgram.render(DFD).svg_inline).group(1) != \
        re.search(r'class="mg (mg-[0-9a-f]{8})"', night).group(1)


def test_text_inside_an_outline_has_no_halo():
    svg = mgram.render("component\ncomponent a : Alpha\ncomponent b : Beta\nuses a -> b : gamma\n").svg
    assert svg.count(">Alpha</text>") == 1 and svg.count(">gamma</text>") == 2


def test_rounded_corners():
    assert rounded([(0, 0), (0, 40), (40, 40)], 0) is None and rounded([(0, 0), (0, 40)], 8) is None
    assert rounded([(0, 0), (0, 40), (40, 40)], 8) == "M0,0L0,32A8,8 0 0 0 8,40L40,40"
    assert rounded([(0, 0), (0, 20), (10, 20), (10, 40)], 8) == "M0,0L0,15A5,5 0 0 0 5,20A5,5 0 0 1 10,25L10,40"
    assert rounded([(0, 0), (0, 40), (14, 40)], 8, ends=(0, 10)) == "M0,0L0,36A4,4 0 0 0 4,40L14,40"
    assert rounded([(0, 0), (0, 40), (40, 40)], 8, gaps=[(-5, 25, 5, 35)]) == "M0,0L0,35A5,5 0 0 0 5,40L40,40"


STATE = ROOT / "examples/state/ota_update.mgram"


def line_paths(d):
    return [p for p in d.scene.items if isinstance(p, sc.Path) and p.cls.startswith("line-")]


def test_corner_radius_per_type_and_theme(tmp_path):
    text = STATE.read_text(encoding="utf-8")
    rounded_, sharp = mgram.render(text), mgram.render(text, theme=toml(tmp_path, "corner_radius = 0\n"))
    assert rounded_.theme.corner_radius == th.ROUND and "A8,8 0 0" in rounded_.svg
    assert not line_paths(sharp) and "A8,8" not in sharp.svg
    assert "A3,3 0 0" in mgram.render(text, theme=toml(tmp_path, "corner_radius = 3\n")).svg
    assert [(w.id, w.pts) for w in rounded_.scene.lines] == [(w.id, w.pts) for w in sharp.scene.lines]
    assert rounded_.findings == sharp.findings


@pytest.mark.parametrize("path", [p for p in EXAMPLES if p.parent.name in ("hydraulic", "sequence")],
                         ids=lambda p: p.stem)
def test_sharp_types(path):
    d = mgram.render(path.read_text(encoding="utf-8"), base=path.parent)
    assert d.theme.corner_radius == 0 and not line_paths(d)


def test_accent_tints_the_greys(tmp_path):
    t = th.load(toml(tmp_path, '[palette]\naccent = "#3A6EA5"\n'))
    p = t.palette
    assert p == dict(th.PALETTE, accent="#3A6EA5", surface="#EDF2F7", line="#9CB6D2", muted="#3A5470")
    assert t.for_type(mgram.registry.types()["hydraulic"]).palette["rl"] == "#1565C0"
    assert ".mg .boundary{fill:none;stroke:#C62828" in mgram.render(DFD, theme=t).svg
    assert th.parse({}).palette == th.DEFAULT.palette == th.PALETTE


def test_accent_explicit_keys_win(tmp_path):
    t = th.load(toml(tmp_path, '[palette]\naccent = "#3A6EA5"\nline = "#000002"\nbg = "#000000"\n'))
    assert t.palette["line"] == "#000002" and t.palette["surface"] == "#050A0F"


@pytest.mark.parametrize("text, msg", [
    ('[palette]\naccent = "blue"\n', "palette accent must be a hex colour like #1565C0, not 'blue'"),
    ('[palette]\naccent = "#36A"\n', "palette accent must be a hex colour"),
    ('[palette]\naccent = "#3A6EA5"\nfg = "black"\n', "palette fg must be a hex colour like #1565C0 to mix it "
                                                      "with accent"),
])
def test_accent_errors(tmp_path, text, msg):
    with pytest.raises(mgram.MgramError, match=re.escape(msg)):
        th.load(toml(tmp_path, text))


def test_highlight_tints_its_fill(tmp_path):
    assert th.load(toml(tmp_path, '[palette]\nhighlight = "#2E7D32"\n')).palette["highlight-fill"] == "#D5E5D6"
    t = th.load(toml(tmp_path, '[palette]\nbg = "#000000"\n'))
    assert t.palette["highlight"] == "#DF8F3A" and t.palette["highlight-fill"] == "#2D1D0C"
    t = th.load(toml(tmp_path, '[palette]\nhighlight = "#2E7D32"\nhighlight-fill = "#EEEEEE"\n'))
    assert t.palette["highlight-fill"] == "#EEEEEE"
    assert th.load(toml(tmp_path, '[palette]\nbg = "white"\n')).palette["highlight-fill"] == "#F9E9D8"


@pytest.mark.parametrize("text, cls", [
    ("state\nstate a highlight : A\n", "hl"),
    ("class\nclass a highlight : A | +x: int\n", "hl-line"),
    ("component\nblock a highlight : A\n", "hl"),
    ("dfd\nstore a highlight : A\n", "hl-fill"),
    ("sequence\nparticipant a highlight\nparticipant b\ncall a -> b : go\n", "hl"),
    ("gantt\ntask t highlight dur=1d : T\nmilestone m highlight after=t : M\n", "hl-mark"),
    ("packet\nfield bits=8 highlight : A\n", "hl-fill"),
])
def test_highlight(text, cls):
    d = mgram.render(text)
    assert cls in classes(d.scene.items) and ".mg .hl" in d.svg
    assert ".mg .hl" not in mgram.render(text.replace(" highlight", "")).svg


def test_highlight_only_on_boxes():
    with pytest.raises(mgram.MgramError, match="initial has no option highlight"):
        mgram.render("state\ninitial s highlight\n")


def test_no_halo_on_filled_tabs():
    svg = mgram.render("sequence\nparticipant a\nparticipant b\nloop : x {\n  call a -> b : go\n}\n"
                           "divider : reset\n").svg
    assert svg.count(">loop</text>") == 1 and svg.count(">reset</text>") == 1 and svg.count(">go</text>") == 2


def test_dark_palette_toml_and_css_vars(tmp_path):
    t = th.load(toml(tmp_path, '[palette]\nfg = "#222222"\n[palette.dark]\nfg = "#EEEEEE"\naccent = "#5B9BD5"\n'))
    assert t.dark_palette["fg"] == "#EEEEEE" and t.dark_palette["bg"] == th.DARK_PALETTE["bg"]
    assert t.dark_palette["surface"] != th.DARK_PALETTE["surface"]  # tinted by accent
    d = mgram.render(DFD, theme=t)
    assert "var(--mg-fg)" not in d.svg and "fill:#222222" in d.svg  # standalone uses resolved hex
    assert "var(--mg-fg)" in d.svg_inline and "--mg-fg:#222222" in d.svg_inline and "--mg-fg:#EEEEEE" in d.svg_inline
    for bad, msg in (('[palette]\ndark = "#000000"\n', "palette.dark must be a table"),
                     ('[palette.dark]\nnope = "#000000"\n', "unknown palette.dark key nope"),
                     ('[palette.dark]\nfg = "</style>"\n', "the values of palette.dark must not contain '<'")):
        with pytest.raises(mgram.MgramError, match=re.escape(msg)):
            th.load(toml(tmp_path, bad))
