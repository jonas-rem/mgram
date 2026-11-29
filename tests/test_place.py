# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram import MgramError, parse, place


def test_statement_order_keeps_the_first_flow_of_a_cycle():
    assert place.statement_order(["a", "b"], [("b", "a"), ("a", "b")]) == ["b", "a"]
    assert place.statement_order(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")]) == ["a", "b", "c"]


def test_statement_order_sources_first_sinks_last():
    assert place.statement_order(["s", "x", "t"], [("x", "t"), ("s", "x")]) == ["s", "x", "t"]


def test_layer_block_longest_path_and_sources_before_their_receiver():
    span = dict.fromkeys("abcd", 1)
    col = place.layer_block(list("abcd"), [("a", "b"), ("b", "c"), ("d", "c")], span, {})
    assert col == {"a": 0, "b": 1, "c": 2, "d": 1}


def test_layer_block_hint_replaces_the_value_and_columns_close_up():
    span = dict.fromkeys("abc", 1)
    col = place.layer_block(list("abc"), [("a", "b"), ("b", "c")], span, {"b": 5})
    assert col == {"a": 0, "b": 1, "c": 2}  # b keeps its place after a; the empty columns close up
    col = place.layer_block(list("abc"), [("a", "b"), ("b", "c")], span, {"c": 0})
    assert col["c"] == col["a"] == 0 and col["b"] == 1


def test_layer_block_attached_unit_shares_the_column_of_its_partner():
    span = dict.fromkeys("abs", 1)
    col = place.layer_block(list("abs"), [("a", "b"), ("b", "s"), ("s", "b")], span, {}, {"s": "b"})
    assert col == {"a": 0, "b": 1, "s": 1}


def test_columns_of_groups_and_attached_stores():
    m = parse("dfd\nexternal e : E\nboundary g : G {\n process p : P\n store s : S\n}\nflow e -> p : x\n"
              "flow p -> s : y\n")
    kids = place.blocks(m)
    assert kids == {None: ["e", "g"], "g": ["p", "s"]}
    col, span, attached = place.columns(m, kids, {"s"}, place.read_hints(m))
    assert attached == {"s": "p"} and col["g"] == 1 and span["g"] == 1


def test_pack_keeps_order_and_aligns_with_a_neighbour():
    units = [place.Unit(0, 0, 2), place.Unit(0, 0, 2), place.Unit(1, 1, 2)]

    def targets(k, at):  # the third unit wants to line up with the second
        return [(at[1], 1, 0, 1)] if k == 2 else []

    at = place.pack(units, targets, lambda k, m: place.SPACE)
    assert at[0] == 0 and at[1] == 2 + place.SPACE and at[2] == at[1]


def test_pack_puts_a_parent_where_the_lines_to_both_children_run_straight():
    units = [place.Unit(1, 1, 2), place.Unit(1, 1, 2), place.Unit(0, 0, 6)]

    def targets(k, at):  # the parent (wide) reaches 2 units to each side of a child's start
        return [(at[0] - 2, 0, 2, 1), (at[1] - 2, 1, 2, 1)] if k == 2 else [(at[2] + 2, 2, 2, 1)]

    at = place.pack(units, targets, lambda k, m: place.SPACE)
    assert abs(at[2] - (at[0] - 2)) <= 2 and abs(at[2] - (at[1] - 2)) <= 2
    assert at[2] + 3 == (at[0] + at[1] + 2) / 2  # centred over the children


def test_read_hints_rejects_a_bad_col():
    with pytest.raises(MgramError, match="col must be an integer"):
        place.read_hints(parse("dfd\nprocess p col=x : P\n"))


def test_pack_lets_a_line_against_the_flow_yield():
    units = [place.Unit(0, 0, 2), place.Unit(0, 0, 2), place.Unit(1, 1, 2)]

    def targets(k, at):  # the third unit lines up with the first (back line) or the second (forward)
        return [(at[0], 0, 0, place.BACK), (at[1], 1, 0, 1)] if k == 2 else []

    at = place.pack(units, targets, lambda k, m: place.SPACE)
    assert at[2] == at[1]


ALIGNED = """state
initial s
align s a b c
state a : A
state b : B
state c : C
state x : X wide state
transition s -> a
transition a -> b
transition b -> c
transition a -> x
transition x -> c
transition c -> a : back
"""


def test_align_puts_the_centres_on_one_axis():
    d = mgram.render(ALIGNED)
    xs = {round((s.box[0] + s.box[2]) / 2, 1) for s in d.scene.elements if s.id in "sabc"}
    assert len(xs) == 1


@pytest.mark.parametrize("src, msg", [
    ("align a q", "unknown element 'q'"),
    ("align a b\nalign b c", "already aligned"),
    ("align b x", "share a column"),
])
def test_align_errors(src, msg):
    with pytest.raises(mgram.MgramError, match=msg):
        mgram.render(ALIGNED.replace("align s a b c", src))


def test_align_needs_the_placer():
    with pytest.raises(mgram.MgramError, match="align needs the placer"):
        mgram.render("sequence\nparticipant a : A\nparticipant b : B\nalign a b\n")
