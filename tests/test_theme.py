import re
import pytest

import multigram
from multigram import theme as th
from multigram.cli import main
from multigram.svg import classes
from test_golden import EXAMPLES, compare

DFD = "dfd\nboundary b : B {\n  external a : A\n}\nprocess p : P\nflow a -> p : data\nflow p -> a : reply\n"
TYPES = ["hydraulic", "dfd", "sequence", "class", "component", "state"]


def light_colours():
    out = set(th.PALETTE.values())
    for t in multigram.diagram_types().values():
        out |= set(t.palette.values())
    return out


def toml(tmp_path, text):
    path = tmp_path / "t.toml"
    path.write_text(text)
    return path


def test_load_builtin():
    assert th.load(None) is th.DEFAULT and th.load("default") is th.DEFAULT
    assert th.load("dark").palette["bg"] == th.DARK["bg"] and th.load("dark").base == "dark"
    assert th.load(th.THEMES["dark"]) is th.THEMES["dark"]


def test_load_file(tmp_path):
    t = th.load(toml(tmp_path, 'extends = "dark"\nfont_size = 13\n[palette]\nfg = "#EEEEEE"\nboundary = "#FF8A80"\n'
                               '[fonts]\nhtml = "Inter"\n[styles]\nframe = "fill:none;stroke:{fg}"\n'))
    assert t.base == "dark" and t.font_size == 13 and t.palette["bg"] == th.DARK["bg"]
    assert t.palette["fg"] == "#EEEEEE" and t.fonts["html"] == "Inter" and t.fonts["file"] == th.FONTS["file"]
    svg = multigram.render(DFD, theme=t).svg
    assert ".mg .boundary{fill:none;stroke:#FF8A80" in svg and "font-size:13px" in svg


def test_extends_default(tmp_path):
    t = th.load(str(toml(tmp_path, '[palette]\nfg = "#000001"\n')))
    assert t.base == "default" and t.palette["bg"] == th.PALETTE["bg"]
    assert "#000001" in multigram.render(DFD, theme=t).svg


@pytest.mark.parametrize("text, msg", [
    ("colour = 1\n", "unknown key colour (valid: extends, palette"),
    ('[palette]\nfgg = "#000"\n', "unknown palette key fgg (valid: fg, muted"),
    ('[styles]\nframe = "stroke:{nope}"\n', "unknown placeholder in style frame: nope"),
    ('extends = "neon"\n', "not a built-in theme"),
    ("font_size = -1\n", "font_size must be a positive number"),
])
def test_file_errors(tmp_path, text, msg):
    with pytest.raises(multigram.MultigramError, match=re.escape(msg)):
        th.load(toml(tmp_path, text))


def test_unknown_theme():
    with pytest.raises(multigram.MultigramError, match="built-in themes: default, dark"):
        th.load("neon")


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_dark_has_no_light_colour(path):
    text = path.read_text(encoding="utf-8")
    svg = multigram.render(text, theme="dark", base=path.parent).svg
    assert svg != multigram.render(text, base=path.parent).svg
    assert not {c for c in light_colours() if c in svg}


@pytest.mark.parametrize("name", TYPES)
def test_dark_catalog(name):
    assert not {c for c in light_colours() if c in multigram.catalog(name, "dark").svg}


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_css_only_used_classes(path):
    d = multigram.render(path.read_text(encoding="utf-8"), base=path.parent)
    css = set(re.findall(r"^\.mg \.([\w-]+)\{", d.svg, re.M))
    assert css == classes(d.scene.items) & set(d.theme.styles)


def test_inline_background():
    assert 'fill="#' not in multigram.render(DFD).svg_inline
    assert f'fill="{th.DARK["bg"]}"' in multigram.render(DFD, theme="dark").svg_inline


@pytest.mark.parametrize("path", [p for p in EXAMPLES if p.stem in ("wp_fbh_tww", "sensor_node")],
                         ids=lambda p: p.stem)
def test_dark_golden(path, update_golden):
    d = multigram.render(path.read_text(encoding="utf-8"), theme="dark", title=path.stem, base=path.parent)
    compare(f"dark-{path.parent.name}-{path.stem}.svg", d.svg, update_golden)


def test_cli_theme(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text(DFD)
    for args in (["render", str(src)], ["catalog", "dfd"]):
        with pytest.raises(SystemExit) as e:
            main(args + ["--theme", "dark"])
        assert e.value.code == 0 and th.DARK["bg"] in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        main(["render", str(src), "--theme", str(tmp_path / "none.toml")])
    assert e.value.code == 2 and "multigram: theme" in capsys.readouterr().err


def test_sphinx_theme(tmp_path):
    pytest.importorskip("sphinx")
    from test_sphinx import build, project
    src = project(tmp_path, {"t.toml": '[palette]\nfg = "#000001"\n', "index.rst": (
        "T\n=\n\n.. multigram::\n\n" + "".join(f"   {line}\n" for line in DFD.splitlines())
        + "\n.. multigram-catalog:: dfd\n   :theme: dark\n")})
    (src / "conf.py").write_text('extensions = ["multigram.sphinx"]\nmultigram_theme = "t.toml"\n')
    assert build(src, tmp_path / "out") == ""
    first, second = (tmp_path / "out/html/index.html").read_text().split("dfd catalog")[0:2]
    assert "#000001" in first and th.DARK["bg"] not in first and th.DARK["bg"] in second


def test_text_inside_an_outline_has_no_halo():
    svg = multigram.render("component\ncomponent a : Alpha\ncomponent b : Beta\nuses a -> b : gamma\n").svg
    assert svg.count(">Alpha</text>") == 1 and svg.count(">gamma</text>") == 2
