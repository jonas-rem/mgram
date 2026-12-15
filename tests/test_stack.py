# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram import MgramError
from mgram.types.stack import GAP, LAYER_GAP, PAD


def render(body, head="stack\n", **kw):
    return mgram.render(head + body, **kw)


def checks(body, head="stack\n"):
    return [f.check for f in render(body, head=head).findings]


def box(d, i):
    return next(s.box for s in d.scene.elements if s.id == i)


def frame(d, i):
    return next(f.box for f in d.scene.frames if f.id == i)


BASIC = """\
layer top : Interfaces | HTTP & SSE {
  block ui : Web UI | Tabler, HTMX
  block api : REST API | /api/v1/
}
layer mid highlight : Application {
  group core span=2 : Core Services {
    block a : Ingest | validation
    block b : Domain | state, jobs
  }
  block w : Workers | async queue
}
layer bot shade : Infrastructure {
  block db : Database | PostgreSQL
  block mq : Broker | Valkey
}
aside ops shade : Operations {
  block dep : Deploy | Compose, Ansible
  block log : Logs | VictoriaLogs
}
"""


def test_layers_and_aside_layout():
    d = render(BASIC)
    assert d.findings == []
    ft, fm, fb, fo = (frame(d, k) for k in ("top", "mid", "bot", "ops"))
    assert ft[3] + LAYER_GAP == fm[1] and fm[3] + LAYER_GAP == fb[1]
    assert ft[0] == fm[0] == fb[0] == 0
    assert ft[2] == fm[2] == fb[2]
    assert fo[0] == ft[2] + LAYER_GAP and fo[1] == ft[1] and fo[3] == fb[3]
    assert fo[2] == pytest.approx(720 - 2 * d.theme.pad)


def test_title_column_aligns_layer_contents():
    d = render(BASIC)
    xs = {box(d, "ui")[0], frame(d, "core")[0], box(d, "db")[0]}
    assert len(xs) == 1 and xs.pop() > PAD + 40
    assert box(d, "ui")[2] + GAP == pytest.approx(box(d, "api")[0])


def test_aside_blocks_keep_natural_height():
    d = render(BASIC)
    dep, log = box(d, "dep"), box(d, "log")
    assert dep[3] - dep[1] == log[3] - log[1] < (frame(d, "ops")[3] - frame(d, "ops")[1]) / 3
    assert dep[3] + GAP == log[1]


def test_nested_group_and_span_alignment():
    d = render(BASIC)
    fc, bw = frame(d, "core"), box(d, "w")
    assert fc[1] == bw[1] and fc[3] == bw[3]
    assert (fc[2] - fc[0]) > (bw[2] - bw[0]) * 1.8
    ba, bb = box(d, "a"), box(d, "b")
    assert fc[0] + PAD == pytest.approx(ba[0]) and bb[2] + PAD == pytest.approx(fc[2])
    assert ba[1] == bb[1] and ba[3] == bb[3]


def test_cols_wraps_into_grid():
    body = """\
layer cols=3 : Subsystems {
  block b1 : One
  block b2 : Two
  block b3 : Three
  block b4 : Four
  block b5 : Five
}
"""
    d = render(body)
    assert d.findings == []
    b1, b2, b3, b4, b5 = (box(d, f"b{i}") for i in range(1, 6))
    assert b1[1] == b2[1] == b3[1]
    assert b4[1] == b5[1] and b4[1] == pytest.approx(b1[3] + GAP)
    assert b1[0] == pytest.approx(b4[0])


def test_explicit_rows_and_left_aside():
    body = """\
aside left w=25 : Cross-cutting {
  block sec : Security | TLS, RBAC
  block obs : Observability | Logs
}
layer : Platform {
  row {
    block a : Wide A
    block b : Wide B
  }
  row {
    block c : Narrow C
    block d : Narrow D
    block e : Narrow E
  }
}
"""
    d = render(body)
    assert d.findings == []
    assert box(d, "sec")[2] < box(d, "a")[0]
    assert box(d, "a")[3] + GAP == pytest.approx(box(d, "c")[1])
    assert (box(d, "a")[2] - box(d, "a")[0]) > (box(d, "c")[2] - box(d, "c")[0])


def test_flags_without_ids_and_styles():
    body = """\
layer shade : Context {
  block highlight : Focus | active
  block shade : Muted
}
"""
    d = render(body)
    assert d.findings == []
    assert 'class="stack-layer-shade"' in d.svg
    assert 'class="stack-block-highlight"' in d.svg
    assert 'class="stack-block-shade"' in d.svg
    assert all(f.id.startswith("@") for f in d.scene.frames)


def test_detail_marker_and_word_overflow():
    body = "layer : L {\n" + "".join(f"  block : B{k} | stream_flash_buffered_write()\n" for k in range(6)) + "}\n"
    assert "label-fit" in checks(body)


def test_empty_check():
    assert checks("layer : Empty {\n}\n") == ["empty"]
    assert checks("layer : L {\n  group : G {\n  }\n}\n") == ["empty"]


@pytest.mark.parametrize("body, msg", [
    ("block : A\n", "belongs inside"),
    ("group : G {\n  block : A\n}\n", "belongs inside"),
    ("row {\n  block : A\n}\n", "belongs inside"),
    ("layer : A {\n  layer : B {\n    block : C\n  }\n}\n", "top level"),
    ("layer : A {\n  aside : B {\n    block : C\n  }\n}\n", "top level"),
    ("layer : A {\n  row : Bad {\n    block : C\n  }\n}\n", "takes no label"),
    ("layer : A {\n  row {\n    row {\n      block : C\n    }\n  }\n}\n", "inside another row"),
    ("layer highlight shade : A {\n  block : B\n}\n", "highlight or shade"),
    ("layer a highlight=1 : A {\n  block : B\n}\n", "is a flag"),
    ("layer cols=0 : A {\n  block : B\n}\n", "cols must be"),
    ("layer : A {\n  block span=abc : B\n}\n", "span must be"),
    ("layer : A {\n  block : B\n}\naside w=80 : S {\n  block : C\n}\n", "w must be 10..50"),
    ("layer : A {\n  block : B\n}\naside : S1 {\n  block : C\n}\naside : S2 {\n  block : D\n}\n", "at most one"),
    ("aside : S {\n  block : C\n}\n", "needs a layer"),
    ("layer : A {\n  block : B\n}\ntext at 0,0 : t\n", "no 'text at'"),
])
def test_errors(body, msg):
    with pytest.raises(MgramError, match=msg):
        render(body)


def test_catalog_renders_without_findings():
    assert mgram.catalog("stack").findings == []
