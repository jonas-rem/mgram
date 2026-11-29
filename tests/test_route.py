# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path
from types import SimpleNamespace as NS

import mgram
from mgram import route

EXAMPLES = Path(__file__).parent.parent / "examples"
JOG = ("state\ninitial s\nstate i : Idle\nstate a : Advertising | entry / start\nstate p : Pairing\n"
       "state x : Sending | do / indicate records\ntransition s -> i\ntransition i -> a\ntransition a -> p\n"
       "transition p -> x : bonded\ntransition x -> i : done\n")


def last(text):
    d = mgram.render(text)
    assert d.findings == []
    return d.layout.connections[-1]


def test_a_port_slides_along_its_side_to_drop_a_jog(monkeypatch):
    r = last(JOG)
    assert len(r.pts) == 4 and (r.a.side, r.b.side) == ("n", "s")
    assert abs(r.a.pt[0] - r.pts[1][0]) < 0.5 and abs(r.a.pt[0] - 80) >= 20  # p -> x ends at x = 80
    monkeypatch.setattr(route, "straighten", lambda *a: None)
    assert len(last(JOG).pts) == 6


def test_an_end_takes_the_neighbouring_side_for_an_l_shape(monkeypatch):
    r = last((EXAMPLES / "class" / "sensor_driver.mgram").read_text())
    assert len(r.pts) == 3 and (r.a.side, r.b.side) == ("e", "n")
    monkeypatch.setattr(route, "straighten", lambda *a: None)
    assert len(last((EXAMPLES / "class" / "sensor_driver.mgram").read_text()).pts) == 4


def test_a_named_side_stays():
    r = last((EXAMPLES / "class" / "sensor_driver.mgram").read_text().replace("sensor -> meas", "sensor.s -> meas"))
    assert r.a.side == "s" and len(r.pts) == 4


def test_room_keeps_spacing_and_order_on_a_side():
    el = NS(box=(0, 0, 100, 40))
    e, left, right = NS(el=el, side="n", pt=(50, 0)), NS(el=el, side="n", pt=(20, 0)), NS(el=el, side="n", pt=(70, 0))
    ends = [e, left, right]
    assert route.room(e, "n", (45, 0), ends, 20)
    assert not route.room(e, "n", (55, 0), ends, 20)  # within a grid unit of the right one
    assert not route.room(e, "n", (90, 0), ends, 20)  # passes the right one
    assert route.room(e, "e", (100, 20), ends, 20)


def test_spots_stay_within_reach_and_on_named_sides():
    p = NS(box=(0, 0, 100, 40), sym=NS(round=False, texts=[]))
    e = NS(el=p, side="s", free=False)
    assert {s for s, _ in route.spots(e, 20)} == {"s"}
    assert all(abs(x - 50) <= route.reach(p, "s", 20) for _, (x, _) in route.spots(e, 20))
    e.free = True
    assert {s for s, _ in route.spots(e, 20)} == {"s", "e", "w"}
