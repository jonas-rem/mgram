# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram import MgramError


def render(body, head="layers\n", **kw):
    return mgram.render(head + body, **kw)


def checks(body):
    return [f.check for f in render(body).findings]


def box(d, i):
    return next(s.box for s in d.scene.elements if s.id == i)


TWO = """\
layer a : ISR | blocking forbidden {
  cell x : UART ISR | posts
  cell y : Timer ISR
}
seam s : Queue seam | k_work_submit()
layer b highlight pipe : Work queue | blocking allowed {
  cell p : Decode
  cell q : Handle
  cell r : Reply
}
"""


def test_layers_and_seams_stack_in_source_order():
    d = render(TWO)
    assert d.findings == [] and [u.id for u in d.layout.units] == ["a", "s", "b"]
    fa, fb = (f.box for f in d.scene.frames)
    assert fa[3] < fb[1] and fa[2] == fb[2] == 720 - 2 * d.theme.pad
    assert box(d, "x")[3] < box(d, "p")[1]


def test_cells_share_the_layer_width_and_a_pipe_draws_arrows():
    d = render(TWO)
    widths = {round(box(d, i)[2] - box(d, i)[0], 3) for i in "pqr"}
    assert len(widths) == 1 and d.svg.count('class="arrow"') == 2
    assert 'class="layer-highlight"' in d.svg and 'class="layer"' in d.svg


def test_flags_without_an_id():
    d = render("layer shade : Driver | blocking allowed {\n  cell : Flash\n}\n"
               "layer shade : Context | blocking allowed {\n  cell : Radio\n}\n"
               "layer pipe : Pipeline | blocking allowed {\n  cell : A\n  cell : B\n}\n")
    assert d.svg.count('class="layer-shade"') == 2 and d.svg.count('class="arrow"') == 1 and d.findings == []
    assert all(f.id.startswith("@") for f in d.scene.frames)


def test_long_cell_text_wraps_and_a_bang_line_is_a_violation():
    d = render("layer : ISR | blocking forbidden {\n  cell c : Shell | parses the command line and "
               "dispatches the handler of each group | !blocks on the UART\n  cell : A\n  cell : B\n  cell : C\n}\n")
    lab = next(b for b in d.scene.labels if b.owner == "c")
    assert len(lab.lines) > 3 and "blocks on the UART" in lab.lines and d.findings == []
    assert 'class="t small warn"' in d.svg


def test_a_word_too_long_for_its_cell_is_reported():
    body = "layer : L | rule {\n" + "".join(f"  cell : C{k} | stream_flash_buffered_write()\n" for k in range(6))
    assert "label-fit" in checks(body + "}\n")


def test_rule_and_seam_checks():
    assert checks("layer : ISR {\n  cell : A\n}\n") == ["rule"]
    assert checks("seam : Top\nlayer : ISR | rule {\n  cell : A\n}\n") == ["seam"]
    found = render("layer : ISR | r {\n}\nseam : A\nseam : B\nlayer : T | r {\n}\n").findings
    assert [f.check for f in found] == ["seam", "seam"]


def test_size_overflow_is_reported():
    body = "".join(f"layer : L{k} | rule {{\n  cell : A\n}}\nseam : S{k}\n" for k in range(8))
    assert "size" in checks(body + "layer : End | rule {\n  cell : A\n}\n")


@pytest.mark.parametrize("body, msg", [
    ("cell : A\n", "belongs inside a layer"),
    ("layer : A | r {\n  seam : S\n}\n", "stands between two layers"),
    ("layer : A | r {\n  layer : B | r {\n  }\n}\n", "not another layer"),
    ("layer highlight shade : A | r {\n}\n", "highlight or shade"),
    ("layer a pipe=1 : A | r {\n}\n", "is a flag"),
    ("seam : S\n", "needs a layer"),
    ("layer : A | r {\n}\ntext at 0,0 : t\n", "no 'text at'"),
    ("layer : A | r {\n  cell a\n  cell b\n}\nflow a -> b\n", "unknown connection kind"),
])
def test_errors(body, msg):
    with pytest.raises(MgramError, match=msg):
        render(body)


def test_catalog_renders_without_findings():
    assert mgram.catalog("layers").findings == []
