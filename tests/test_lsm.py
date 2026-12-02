# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram


def test_catalog_clean():
    d = mgram.catalog("lsm")
    assert d.findings == []
    assert "<svg" in d.svg


def test_canonical_row_order():
    src = """\
lsm
initial to=a
state a {
  state sub
  on to=a : GO
  history to=sub
  initial to=sub
  exit : bye
  entry : hi
}
"""
    d = mgram.render(src)
    assert d.findings == []
    kinds = [r.kind for r in d.layout.rows]
    assert kinds == ["top_init", "state", "entry", "exit", "initial", "history", "on", "state"]


def test_lane_sharing_and_separate_flag():
    base = """\
lsm{flags}
size tall
initial to=doorClosed
state doorClosed {{
  initial to=off
  history to=off
  on to=doorOpen : OPEN
  on to=toasting : TOAST
  on to=baking : BAKE
  on to=off : OFF
  state heating {{
    initial to=toasting
    state toasting
    state baking
  }}
  state off
}}
state doorOpen {{
  on to=doorClosed history : CLOSE
}}
"""
    shared = mgram.render(base.format(flags=""))
    sep = mgram.render(base.format(flags=" separate"))
    assert shared.findings == []
    assert sep.findings == []
    shared_lanes = max(n.lane for n in shared.layout.nets) + 1
    sep_lanes = max(n.lane for n in sep.layout.nets) + 1
    assert shared_lanes == 5  # Samek Fig. 7: minimum 5 lanes for toaster
    assert sep_lanes > shared_lanes


def test_folding_redirects_targets_and_hides_sources():
    src = """\
lsm
initial to=a
state a {
  initial to=b
  on to=sub1 : GO
  state b fold {
    initial to=sub1
    state sub1 {
      on to=sub2 : NEXT
    }
    state sub2
  }
}
"""
    d = mgram.render(src)
    assert d.findings == []
    state_ids = [r.state_id for r in d.layout.rows if r.kind == "state"]
    assert state_ids == ["a", "b"]
    go_row = next(r for r in d.layout.rows if r.kind == "on")
    assert go_row.target == "b"
    assert "b ..." in d.svg


def test_folded_choice():
    src = """\
lsm
initial to=a
state a {
  on fold : TICK {
    when to=b : [ready]
    else : / wait
  }
}
state b
"""
    d = mgram.render(src)
    assert d.findings == []
    assert [r.kind for r in d.layout.rows] == ["top_init", "state", "on", "state"]
    assert "TICK ..." in d.svg


def test_internal_transition_and_history_and_highlight():
    src = """\
lsm
initial to=op
state op highlight {
  initial to=s1
  history deep to=s1
  on to=off : OFF
  state s1 {
    on : PING / pong
  }
}
state off {
  on to=op history : ON
}
"""
    d = mgram.render(src)
    assert d.findings == []
    ping = next(r for r in d.layout.rows if r.label == "PING")
    assert ping.internal is True
    assert "H*" in d.svg
    assert "hl-fill" in d.svg
    assert "lsm-rail-hl" in d.svg


def test_semantic_checks():
    # Missing top-level initial and composite initial
    d1 = mgram.render("lsm\nstate a {\n  state b\n}\n")
    checks1 = {f.check for f in d1.findings}
    assert "initial" in checks1

    # Initial targeting state outside composite
    d2 = mgram.render("lsm\ninitial to=a\nstate a {\n  initial to=c\n  state b\n}\nstate c\n")
    assert any(f.check == "initial" and "not inside" in f.message for f in d2.findings)

    # Unreachable state
    d3 = mgram.render("lsm\ninitial to=a\nstate a\nstate orphan\n")
    assert [f.check for f in d3.findings] == ["unreachable"]

    # History transition to state without history
    d4 = mgram.render("lsm\ninitial to=a\nstate a {\n  on to=b history : GO\n}\nstate b\n")
    assert [f.check for f in d4.findings] == ["history"]

    # Choice with < 2 branches and branch after else
    d5 = mgram.render("lsm\ninitial to=a\nstate a {\n  on : EV {\n    when to=a : [x]\n  }\n}\n")
    assert [f.check for f in d5.findings] == ["choice"]

    d6 = mgram.render("lsm\ninitial to=a\nstate a {\n  on : EV {\n    else to=a\n    when to=a : [x]\n  }\n}\n")
    assert [f.check for f in d6.findings] == ["choice"]

    # Ambiguous trigger
    d7 = mgram.render("lsm\ninitial to=a\nstate a {\n  on to=a : EV\n  on to=a : EV\n}\n")
    assert [f.check for f in d7.findings] == ["ambiguous"]


def test_element_map_and_refs():
    src = """\
lsm
initial to=a
state a ref=REQ_1 {
  on to=a ref=REQ_2 : GO
}
"""
    d = mgram.render(src)
    assert d.findings == []
    by_id = {e["id"]: e for e in d.elements}
    assert by_id["a"]["refs"] == ["REQ_1"]
    assert any(e["refs"] == ["REQ_2"] for e in d.elements)


def test_errors_and_freeze():
    with pytest.raises(mgram.MgramError, match="unknown target state"):
        mgram.render("lsm\ninitial to=missing\nstate a\n")
    with pytest.raises(mgram.MgramError, match="no 'at X,Y'"):
        mgram.render("lsm\ninitial to=a\nstate a at 1,1\n")
    with pytest.raises(mgram.MgramError, match="no free 'text at X,Y'"):
        mgram.render("lsm\ninitial to=a\nstate a\ntext at 1,1 : hi\n")
    with pytest.raises(mgram.MgramError, match="no placer"):
        mgram.freeze("lsm\ninitial to=a\nstate a\n")
    with pytest.raises(mgram.MgramError, match="cannot sit directly inside"):
        mgram.render("lsm\ninitial to=a\nstate a {\n  when to=a : [x]\n}\n")
