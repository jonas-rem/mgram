# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

import pytest

import mgram
from mgram.svg import render

SRC = ("dfd separate\n"
       "boundary b ref=TB1 : Device {\n"
       "process p ref=P1,P2 : Parser\n"
       "}\n"
       "external a : User\n"
       "flow a -> p ref=FLW_IN : data\n"
       "flow a -> p : more\n")


def test_ids_refs_and_hit_stroke():
    svg = mgram.render(SRC).svg
    assert '<g data-id="p" data-refs="P1 P2">' in svg and '<g data-id="b" data-refs="TB1">' in svg
    assert '<g data-id="a">' in svg and '<g data-id="a-&gt;p#2">' in svg
    assert svg.count('class="mg-hit"') == 1 and ".mg .mg-hit{" in svg
    assert 'class="mg-ref"' not in svg


def test_element_map():
    els = {e["id"]: e for e in mgram.render(SRC).elements}
    assert list(els) == ["b", "p", "a", "a->p", "a->p#2"]
    assert els["p"]["refs"] == ["P1", "P2"] and els["p"]["kind"] == "element"
    assert els["b"]["kind"] == "group" and els["a->p"]["refs"] == ["FLW_IN"]
    assert len(els["a->p"]["points"]) >= 2 and "points" not in els["p"]
    x, y, w, h = els["b"]["bbox"]
    px, py, pw, ph = els["p"]["bbox"]
    assert x <= px and y <= py and px + pw <= x + w and py + ph <= y + h


def test_links_wrap_each_part():
    d = mgram.render(SRC)
    svg = render(d.scene, d.theme, html=True, refs={"a->p": "x.html#flw"})
    part = '<a href="x.html#flw" class="mg-ref"><title>FLW_IN</title><g data-id="a-&gt;p"'
    assert svg.count(part) == 2  # the line and its label
    assert ".mg a.mg-ref" in svg


def test_ref_needs_a_value():
    with pytest.raises(mgram.MgramError, match="ref needs a value"):
        mgram.render("dfd\nprocess p ref : P\n")


def test_shared_line_carries_the_refs_of_all_its_flows():
    d = mgram.render("dfd\nexternal a : A\nprocess p : P\nflow a -> p ref=F1 : x\nflow p -> a ref=F2 : y\n")
    assert 'data-refs="F1 F2"' in d.svg


def test_unrendered_connection_does_not_leak_refs_to_other_kind():
    d = mgram.render("block\nblock pmic : PMIC\nblock mcu : MCU\n"
                         "link pmic -> mcu ref=L1 : I2C\npower pmic -> mcu tag ref=P1 : 1V8\n")
    assert 'data-refs="L1"' in d.svg and "P1" not in d.svg
    assert [e["id"] for e in d.elements if e["kind"] == "connection"] == ["pmic->mcu"]
