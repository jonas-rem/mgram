# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import io
import json

import pytest

from mgram.cli import main

GOOD = "hydraulic\nconn a at 0,4\nconn b at 10,4 rot=180\nvl a.p -> b.p\n"


def run(capsys, *args):
    with pytest.raises(SystemExit) as e:
        main(list(args))
    out, err = capsys.readouterr()
    return e.value.code, out, err


def test_render_ok_writes_svg_to_stdout(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text(GOOD)
    code, out, err = run(capsys, "render", str(src))
    assert code == 0 and err == "" and out.startswith("<svg")
    code, out, err = run(capsys, "render", str(src), "-o", str(tmp_path / "x.svg"))
    assert code == 0 and out == err == "" and (tmp_path / "x.svg").read_text().startswith("<svg")


def test_render_stdin(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(GOOD + "pump p at 5,4 rot=90\n"))
    code, out, err = run(capsys, "render", "-")
    assert code == 1 and out.startswith("<svg") and "<stdin>:4: through:" in err


def test_render_findings_and_json(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text(GOOD + "pump p at 5,4 rot=90\n")
    code, out, err = run(capsys, "render", str(src), "-o", str(tmp_path / "o.svg"))
    assert code == 1 and out == "" and f"{src}:4: through:" in err and "fix:" in err
    code, out, err = run(capsys, "render", str(src), "--json")
    data = json.loads(out)
    assert code == 1 and {f["check"] for f in data["findings"]} == {"port", "through"}


def test_render_syntax_error(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text("hydraulic\nblob b at 1,1\n")
    code, out, err = run(capsys, "render", str(src))
    assert code == 2 and out == "" and f"{src}:2: error: unknown statement" in err


def test_types_help_catalog(tmp_path, capsys):
    types_out = run(capsys, "types")[1]
    assert "hydraulic" in types_out
    assert "Hardware block diagrams, e.g. of an IoT device" in types_out
    assert max(len(line) for line in types_out.splitlines()) <= 80
    code, out, _ = run(capsys, "help")
    assert code == 0 and "Quick start" in out and "Workflow" not in out and "mgram help -v" in out
    code, out, _ = run(capsys, "help", "-v")
    assert code == 0 and "Workflow" in out and "Diagram types" in out and "hydraulic" in out
    code, out, _ = run(capsys, "help", "hydraulic")
    assert code == 0 and "valve3" in out and "ports:" in out and "pipe-kind" in out and "Example" in out
    assert "Guidelines" not in out and "mgram help -v hydraulic" in out
    code, out, _ = run(capsys, "help", "-v", "hydraulic")
    assert code == 0 and "Guidelines" in out and "Example" in out
    code, out, _ = run(capsys, "help", "dfd", "-v")
    assert code == 0 and "Guidelines" in out and "trust boundary" in out
    code, out, _ = run(capsys, "catalog", "hydraulic", "-o", str(tmp_path / "c.svg"))
    assert code == 0 and ">heatpump<" in (tmp_path / "c.svg").read_text()


def test_png(tmp_path, capsys):
    pytest.importorskip("cairosvg")
    src = tmp_path / "x.mgram"
    src.write_text(GOOD)
    code, out, _ = run(capsys, "render", str(src), "--png", str(tmp_path / "x.png"), "--pdf", str(tmp_path / "x.pdf"))
    assert code == 0 and out == ""
    assert (tmp_path / "x.png").read_bytes()[:4] == b"\x89PNG"
    assert (tmp_path / "x.pdf").read_bytes()[:4] == b"%PDF"


def test_render_map(tmp_path, capsys):
    src = tmp_path / "x.mgram"
    src.write_text(GOOD.replace("vl a.p -> b.p", "vl a.p -> b.p ref=PIPE_1"))
    code, out, err = run(capsys, "render", str(src), "--map", str(tmp_path / "x.json"))
    assert code == 0 and out.startswith("<svg") and err == ""
    els = json.loads((tmp_path / "x.json").read_text())
    assert [(e["id"], e["refs"]) for e in els] == [("a", []), ("b", []), ("a.p->b.p", ["PIPE_1"])]
    code, out, err = run(capsys, "render", str(src), "--map", "-", "-o", str(tmp_path / "x.svg"))
    assert code == 0 and json.loads(out) == els
    code, out, err = run(capsys, "render", str(src), "--map", "-", "--json")
    assert code == 2 and out == "" and "--map -" in err
