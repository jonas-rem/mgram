import re
import pytest

import multigram
from multigram import theme as th
from multigram.cli import main
from multigram.svg import classes
from test_golden import EXAMPLES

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
    svg = multigram.render(DFD, theme=t).svg
    assert ".mg .boundary{fill:none;stroke:#FF8A80" in svg and "font-size:13px" in svg
    assert "#000001" in multigram.render(DFD, theme=str(toml(tmp_path, '[palette]\nfg = "#000001"\n'))).svg


@pytest.mark.parametrize("text, msg", [
    ("colour = 1\n", "unknown key colour (valid: palette"),
    ('extends = "default"\n', "unknown key extends"),
    ('[palette]\nfgg = "#000"\n', "unknown palette key fgg (valid: fg, muted"),
    ('[styles]\nframe = "stroke:{nope}"\n', "unknown placeholder in style frame: nope"),
    ("font_size = -1\n", "font_size must be a positive number"),
])
def test_file_errors(tmp_path, text, msg):
    with pytest.raises(multigram.MultigramError, match=re.escape(msg)):
        th.load(toml(tmp_path, text))


def test_unknown_theme():
    with pytest.raises(multigram.MultigramError, match="theme 'neon'.*give default or a .toml file"):
        th.load("neon")


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_css_only_used_classes(path):
    d = multigram.render(path.read_text(encoding="utf-8"), base=path.parent)
    css = set(re.findall(r"^\.mg \.([\w-]+)\{", d.svg, re.M))
    assert css == classes(d.scene.items) & set(d.theme.styles)


def test_inline_background(tmp_path):
    assert 'fill="#' not in multigram.render(DFD).svg_inline
    night = multigram.render(DFD, theme=toml(tmp_path, NIGHT))
    assert 'fill="#101010"' in night.svg_inline and 'fill="#101010"' in night.svg


def test_cli_theme(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text(DFD)
    for args in (["render", str(src)], ["catalog", "dfd"]):
        with pytest.raises(SystemExit) as e:
            main(args + ["--theme", str(toml(tmp_path, NIGHT))])
        assert e.value.code == 0 and "#101010" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        main(["render", str(src), "--theme", str(tmp_path / "none.toml")])
    assert e.value.code == 2 and "multigram: theme" in capsys.readouterr().err


def test_sphinx_theme(tmp_path):
    pytest.importorskip("sphinx")
    from test_sphinx import build, project
    src = project(tmp_path, {"t.toml": '[palette]\nfg = "#000001"\n', "night.toml": NIGHT, "index.rst": (
        "T\n=\n\n.. multigram::\n\n" + "".join(f"   {line}\n" for line in DFD.splitlines())
        + "\n.. multigram-catalog:: dfd\n   :theme: night.toml\n")})
    (src / "conf.py").write_text('extensions = ["multigram.sphinx"]\nmultigram_theme = "t.toml"\n')
    assert build(src, tmp_path / "out") == ""
    first, second = (tmp_path / "out/html/index.html").read_text().split("dfd catalog")[0:2]
    assert "#000001" in first and "#101010" not in first and "#101010" in second


def test_text_inside_an_outline_has_no_halo():
    svg = multigram.render("component\ncomponent a : Alpha\ncomponent b : Beta\nuses a -> b : gamma\n").svg
    assert svg.count(">Alpha</text>") == 1 and svg.count(">gamma</text>") == 2
