# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Hydraulic plans (Hydraulikschema) of heat pump systems."""
from __future__ import annotations

import math

from ..geometry import on_box, on_seg
from ..registry import (Check, ConnectionKind, DiagramType, E, ElementKind, GroupKind, N, Port, S, Symbol,
                        W, half_size)
from ..scene import Circle, Path, Polygon, Polyline, Rect, Text
from ..theme import line_styles

SIDES = {"n": 0, "e": 90, "s": 180, "w": 270}


def el(x, y, d):
    return Port(x, y, *d, family="el")


def tank(hw, hh):
    return Rect(-hw, -hh, hw, hh, "sym", rx=hw, ry=min(hw * 0.45, hh / 2))


def pump_prims(x, y, r):
    a, b = r * math.cos(math.radians(60)), r * math.sin(math.radians(60))
    return [Circle(x, y, r), Polyline([(x + r, y), (x - a, y - b), (x - a, y + b), (x + r, y)])]


def heatpump(o, g):
    hw, hh = half_size(o, 4, 4, g)
    yp, xc = hh - g, -hw + 12
    n = 2 * max(2, round(yp / 8))
    cond = [(xc, -yp)] + [(xc + (5 if i % 2 else -5), -yp + 2 * yp * i / n) for i in range(1, n)] + [(xc, yp)]
    return Symbol([Rect(-hw, -hh, hw, hh, "sym"), Polyline([(xc, -yp), (hw, -yp)]),
                   Polyline([(xc, yp), (hw, yp)]), Polyline(cond)] + pump_prims(hw - 16, -yp, 8),
                  {"vl": Port(hw, -yp, *E, "vl", "out", True), "rl": Port(hw, yp, *E, "rl", "in", True),
                   "src_in": Port(-hw, -yp, *W, role="in"), "src_out": Port(-hw, yp, *W, role="out")},
                  (-hw, -hh, hw, hh), [Text(xc + 10 + (hw - 16 - 8 - xc - 10) / 2, 0, "HP", "t big")])


def pump(o, g):
    r = 12
    return Symbol(pump_prims(0, 0, r),
                  {"in": Port(-r, 0, *W, role="in", need=True), "out": Port(r, 0, *E, role="out", need=True),
                   "el": el(0, -r, N)}, (-r, -r, r, r))


def valve3(o, g):
    t, s = 14, 8
    tri = {"ab": [(0, 0), (-t, -s), (-t, s)], "a": [(0, 0), (t, -s), (t, s)], "b": [(0, 0), (-s, t), (s, t)]}
    closed = o.get("closed")
    if closed not in (None, "a", "b"):
        raise ValueError(f"closed={closed}, expected a or b")
    prims = [Polygon(p, "sym-f" if k == closed else "sym") for k, p in tri.items()]
    prims += [Polyline([(0, 0), (0, -16)]), Circle(0, -24, 8)]
    i, x = ("out", "in") if "merge" in o else ("in", "out")
    return Symbol(prims, {"ab": Port(-t, 0, *W, role=i, need=True), "a": Port(t, 0, *E, role=x, need=True),
                          "b": Port(0, t, *S, role=x, need=True), "el": el(0, -32, N)},
                  (-t, -32, t, t), [Text(0, -24, "M", "t small b")])


def sensor(o, g):
    side = o.get("side")
    if side is not None and side not in SIDES:
        raise ValueError(f"side={side}, expected n, e, s or w")
    st, r = float(o.get("stem", 1)) * g, 9
    cy = -st - r if st else 0
    prims = ([Polyline([(0, 0), (0, -st)]), Circle(0, 0, 2.5, "sym-f")] if st else []) + [Circle(0, cy, r)]
    return Symbol(prims, {"el": el(0, cy - r, N)}, (-r, cy - r, r, 0 if st else r),
                  [Text(0, cy, str(o.get("text", "T")), "t small b")], SIDES.get(side))


def buffer(o, g):
    hw, hh = half_size(o, 3, 6, g)
    ports = {"top": Port(0, -hh, *N), "bottom": Port(0, hh, *S)}
    for i, y in enumerate((-(hh - g), 0, hh - g), 1):
        ports[f"w{i}"], ports[f"e{i}"] = Port(-hw, y, *W), Port(hw, y, *E)
    return Symbol([tank(hw, hh)], ports, (-hw, -hh, hw, hh))


def lance(prims, ports, hh, top, g):
    """Zirkulationslanze: enters through the ww connection into the upper coil."""
    prims.append(Polyline([(g, -hh), (g, top + g), (0, top + g)]))
    ports["zirk"] = Port(g, -hh, *N, "zirk", "in", True)


def hygiene(o, g):
    hw, hh = half_size(o, 3, 6, g)
    yp, xl, xr, top, n = hh - g, -hw + 9, hw - 9, -hh + 18, 10
    coil = [(hw, yp), (xr, yp)] + [(xl if i % 2 else xr, yp + (top - yp) * i / n) for i in range(1, n + 1)]
    coil += [(0, top), (0, -hh)]
    prims = [tank(hw, hh), Polyline(coil)]
    ports = {"vl": Port(-hw, -yp, *W, "vl", "in", True), "rl": Port(-hw, yp, *W, "rl", "out", True),
             "kw": Port(hw, yp, *E, "kw", "in", True), "ww": Port(0, -hh, *N, "ww", "out", True)}
    if "zirk" in o:
        lance(prims, ports, hh, top, g)
    return Symbol(prims, ports, (-hw, -hh, hw, hh))


def combi(o, g):
    hw, hh = half_size(o, 3, 10, g)
    yp, xl, xr, top, bot, n = hh - g, -hw + 9, hw - 9, -hh + 18, hh - 14, 16
    coil = [(0, hh), (0, bot)] + [(xl if i % 2 else xr, bot + (top - bot) * i / n) for i in range(1, n + 1)]
    coil += [(0, top), (0, -hh)]
    ys, yh = hh / 3, yp - 2 * g  # lower third heating water, upper two thirds hot water
    if yh <= ys:
        raise ValueError("h too small for the heating zone ports below the stratification line")
    prims = [tank(hw, hh), Polyline([(-hw, ys), (hw, ys)], "strat"), Polyline(coil)]
    ports = {"ww_vl": Port(-hw, -yp, *W, "vl", "in"), "ww_rl": Port(-hw, yh - g, *W, "rl", "out"),
             "hz_vl": Port(-hw, yh, *W, "vl", "in"), "rl": Port(-hw, yp, *W, "rl", "out", True),
             "hk_vl": Port(hw, yh, *E, "vl", "out"), "hk_rl": Port(hw, yp, *E, "rl", "in"),
             "kw": Port(0, hh, *S, "kw", "in", True), "ww": Port(0, -hh, *N, "ww", "out", True)}
    if "zirk" in o:
        lance(prims, ports, hh, top, g)
    return Symbol(prims, ports, (-hw, -hh, hw, hh))


def ufh(o, g):
    hw, hh = half_size(o, 4, 3, g)
    xl, xr, yp = -hw + 8, hw - 8, hh - g
    n = 2 * max(3, round(yp / 8))
    m = []
    for i in range(n):
        y = -yp + i * 2 * yp / (n - 1)
        m += [(xl, y), (xr, y)] if i % 2 == 0 else [(xr, y), (xl, y)]
    m[0], m[-1] = (-hw, m[0][1]), (-hw, m[-1][1])
    return Symbol([Rect(-hw, -hh, hw, hh, "sym"), Polyline(m)],
                  {"vl": Port(-hw, -yp, *W, "vl", "in", True), "rl": Port(-hw, yp, *W, "rl", "out", True)},
                  (-hw, -hh, hw, hh))


def expansion(o, g):
    hw, hh, ry = 12, 15, 9
    water = Path(f"M{-hw},0 V{hh - ry} A{hw},{ry} 0 0 0 {hw},{hh - ry} V0 Z", "sym-s")
    return Symbol([Polyline([(0, hh), (0, g)]), Rect(-hw, -hh, hw, hh, "sym", rx=hw, ry=ry), water,
                   Polyline([(-hw, 0), (hw, 0)])], {"p": Port(0, g, *S, need=True)}, (-hw, -hh, hw, g))


def separator(o, g):
    r, top, mid, bot = 12, -10, 5, 14
    return Symbol([Polygon([(-r, top), (r, top), (r, mid), (3, bot), (-3, bot), (-r, mid)]),
                   Polygon([(-6, mid + 4), (6, mid + 4), (3, bot), (-3, bot)], "sym-f"),
                   Path("M-4.5,2 V-3 A4.5,4.5 0 0 1 4.5,-3 V2", "ln-thick")],
                  {"in": Port(-r, 0, *W, role="in", need=True), "out": Port(r, 0, *E, role="out", need=True)},
                  (-r, top, r, bot))


def conn(o, g):
    return Symbol([Circle(0, 0, 4.5)], {"p": Port(4.5, 0, *E)}, (-4.5, -4.5, 4.5, 4.5))


def tee(o, g):
    return Symbol([Circle(0, 0, 4.5, "sym-f")], {k: Port(0, 0, *d) for k, d in (("n", N), ("e", E), ("s", S),
                                                                                ("w", W))}, (0, 0, 0, 0))


WH = {"w": "width in grid units", "h": "height in grid units"}
ZIRK = {"zirk": "add port zirk (top, east of ww) for a circulation lance"}

ELEMENTS = [
    ElementKind("heatpump", heatpump, "Heat pump with built-in controller and charging pump; el lines "
                "end on its edge (bare id).", "Heat pump with controller", WH, edge_ends=("el",)),
    ElementKind("pump", pump, "Circulation pump; the triangle points in flow direction.", "Circulation pump"),
    ElementKind("valve3", valve3, "3-way diverter valve with motor.", "3-way diverter valve",
                {"closed": "a or b: this way is closed without power (filled)",
                 "merge": "flow a/b -> ab (valve in a return)"}),
    ElementKind("sensor", sensor, "Temperature sensor; `at` is the contact point on a pipe or tank wall. "
                "The bare id names port el.", "Temperature sensor",
                {"side": "n, e, s or w: side the sensor points to", "stem": "stem length in grid units "
                 "(default 1; 0 for an outdoor sensor)", "text": "letter in the circle (default T)"},
                default_port="el", label_order=("e", "w", "ne", "nw", "se", "sw", "n", "s")),
    ElementKind("buffer", buffer, "Buffer tank.", "Buffer tank", WH),
    ElementKind("hygiene", hygiene, "Hygiene tank: heating water in the tank, drinking water heated in "
                "the coil from kw to ww.", "Hygiene tank", {**WH, **ZIRK}),
    ElementKind("combi", combi, "Combination tank: upper 2/3 hot-water zone, lower 1/3 heating zone, "
                "separated only by stratification (dashed).", "Combination tank", {**WH, **ZIRK}),
    ElementKind("ufh", ufh, "Underfloor heating.", "Underfloor heating", WH),
    ElementKind("tee", tee, "Tee: joins three or more pipes of one kind; ports n e s w or the bare id.",
                "Tee", hub=True),
    ElementKind("conn", conn, "Connection point (house connection, tap).", "Connection point"),
    ElementKind("expansion", expansion, "Membrane expansion vessel: gas above the membrane, water below; "
                "port p 1 unit below `at`, any pipe kind.", "Expansion vessel"),
    ElementKind("separator", separator, "Dirt and magnetite separator, inline in a pipe; `mirror` for "
                "flow east -> west.", "Dirt separator"),
]

PIPE = "%s pipe, written in flow direction"
CONNECTIONS = [
    ConnectionKind("vl", PIPE % "heating flow", "Heating flow"),
    ConnectionKind("rl", PIPE % "heating return", "Heating return"),
    ConnectionKind("kw", PIPE % "cold drinking water", "Cold drinking water (PWC)"),
    ConnectionKind("ww", PIPE % "hot drinking water", "Hot drinking water (PWH)"),
    ConnectionKind("zirk", PIPE % "circulation", "Circulation (PWH-C)"),
    ConnectionKind("el", "electrical or signal line; connects el ports and heat pump edges",
                   "Electrical line", families=frozenset({"el"}), layer=0),
]

PALETTE = dict(vl="#C62828", rl="#1565C0", kw="#2E7D32", ww="#EF6C00", zirk="#7B1FA2", el="#3B3B3B")
STYLES = {}
for _k, _w, _d in (("vl", 2.5, ""), ("rl", 2.5, ""), ("kw", 2.5, ""), ("ww", 2.5, ""), ("zirk", 2.5, "7 4"),
                   ("el", 1, "4 3")):
    STYLES.update(line_styles(_k, _k, _w, _d))


# ---------------------------------------------------------------- semantic checks

def _ends(layout):
    for r in layout.connections:
        for e, at_start in ((r.a, True), (r.b, False)):
            yield r, e, at_start


def _used(layout):
    used, twice = {}, []
    for r, e, _ in _ends(layout):
        if e.port is None or e.el.kind.hub:
            continue
        ref = f"{e.el.id}.{e.port}"
        if ref in used:
            twice.append((ref, used[ref], r))
        used[ref] = r
    return used, twice


def check_ports(layout):
    used, twice = _used(layout)
    for ref, first, r in twice:
        yield r.line, f"port {ref} is used by {first.name} and {r.name}", "join the pipes with a tee"
    for c in layout.elements.values():
        for name, port in c.sym.ports.items():
            if port.need and f"{c.id}.{name}" not in used:
                yield (c.line, f"{c.kind.name} {c.id}: port {name} is not connected (at "
                       f"{layout.u(*c.port(name)[:2])})", f"connect {c.id}.{name} or remove {c.id}")


def check_pipe_kind(layout):
    for r, e, _ in _ends(layout):
        if e.port is None:
            continue
        port = e.el.sym.ports[e.port]
        if port.kind and port.kind != r.kind and r.kind != "el":
            yield r.line, f"{e} expects a {port.kind} pipe, not {r.name}", f"write '{port.kind} ...' or use " \
                                                                             f"another port"


def check_flow(layout):
    for r, e, at_start in _ends(layout):
        if e.port is None:
            continue
        role = e.el.sym.ports[e.port].role
        if role == ("in" if at_start else "out"):
            yield (r.line, f"{e} is a flow {role}let but {r.name} {'starts' if at_start else 'ends'} there; "
                   f"write pipes in flow direction", f"swap the ends: {r.kind} {r.b} -> {r.a}")


def check_tees(layout):
    for c in layout.elements.values():
        if not c.kind.hub:
            continue
        pipes = [r for r in layout.connections if c in (r.a.el, r.b.el)]
        kinds = sorted({r.kind for r in pipes})
        if len(kinds) > 1:
            yield c.line, f"tee {c.id} joins different pipe kinds: {', '.join(kinds)}", "use one tee per pipe kind"
        if len(pipes) < 3:
            yield (c.line, f"tee {c.id} joins fewer than three pipes",
                   "remove the tee and connect the pipes directly")


def check_junctions(layout):
    segs = [(r, a, b) for r in layout.connections for a, b in zip(r.pts, r.pts[1:])]
    ends = [(e.el, r.pts[0] if e is r.a else r.pts[-1]) for r in layout.connections for e in (r.a, r.b)]
    for c, pt in ends:
        for r, a, b in segs:
            if on_seg(pt, a, b, inner=True) and c not in (r.a.el, r.b.el):
                what = f"tee {c.id}" if c.kind.hub else f"end at {c.id}"
                yield (r.line, f"{r.name} passes through {what} at {layout.u(*pt)} without a connection; "
                       f"split it with a tee", f"end {r.kind} at a tee there, or route it with a via point")


def check_el_ports(layout):
    for r in layout.connections:
        if r.b.edge:
            c = r.b.el
            if any(math.dist(r.pts[-1], c.port(n)[:2]) < 8 for n in c.sym.ports):
                yield (r.line, f"{r.name} ends on {c.id} next to a pipe port; let it enter from another side",
                       f"add a via point so that it reaches {c.id} from the top or bottom")


def check_sensors(layout):
    pipes = [(a, b) for r in layout.connections if r.kind != "el" for a, b in zip(r.pts, r.pts[1:])]
    for c in layout.elements.values():
        if c.kind.name != "sensor" or float(c.el.opts.get("stem", 1)) == 0:
            continue
        pt = (c.x, c.y)
        on_pipe = any(on_seg(pt, a, b) for a, b in pipes)
        on_wall = any(on_box(pt, o.box) for o in layout.elements.values()
                      if o.kind.name != "sensor" and not o.kind.hub)
        if not (on_pipe or on_wall):
            yield (c.line, f"sensor {c.id} at {layout.u(*pt)} is not on a pipe or a component outline",
                   "move `at` onto a pipe or a tank wall, or set stem=0 for an outdoor sensor")


CHECKS = [
    Check("port", "a port used twice, or a required port that is not connected", check_ports),
    Check("pipe-kind", "a pipe kind that does not fit the port (rl on wp.vl)", check_pipe_kind),
    Check("flow", "a pipe against the flow direction of a port", check_flow),
    Check("tee", "a tee that joins different pipe kinds or fewer than three pipes", check_tees),
    Check("junction", "a pipe that passes a port or tee without a connection", check_junctions),
    Check("el-port", "an el line that ends on the heat pump next to a pipe port", check_el_ports),
    Check("sensor", "a sensor that is not on a pipe or a symbol outline", check_sensors),
]

EXAMPLE = """\
hydraulic legend
heatpump wp at 3,8 h=6 : HP1 | Air-to-water heat pump
sensor t1 at 8,6 : T1 | Flow
valve3 usv at 13,6 closed=b label=ne : DV | A: UFH, B: DHW
ufh fbh at 22,8 h=6 : UFH | Underfloor heating
hygiene sp at 17,16 : ST1 | Hygiene tank
tee j1 at 10,10
conn kw at 22,18 rot=180 : CW
conn ww at 17,11.5 rot=90 : HW
vl wp.vl -> usv.ab flow : Flow
vl usv.a -> fbh.vl flow
vl usv.b -> sp.vl
rl fbh.rl -> j1 flow : Return
rl sp.rl -> j1
rl j1 -> wp.rl
kw kw.p -> sp.kw
ww sp.ww -> ww.p
el t1 -> wp via 8,3.5 4,3.5
el usv.el -> wp via 13,3 3,3
"""

DOC = """\
Hydraulic plans of heat pump systems. Elements sit on the grid with
`at X,Y`; pipes run orthogonally from port to port. Write pipes in flow
direction; `flow` draws an arrow on the longest segment. Junctions need a
tee. Where two pipes cross, the later one cuts a gap into the earlier one."""

GUIDE = """\
- Collect the system first: heat source, storage, consumers (heating
  circuits, domestic hot water), pumps, valves and sensors. Ask for what is
  missing instead of inventing parts; name open points in a label or report
  them.
- Sketch the layout on the grid before writing coordinates. Write all
  elements first, then the pipes in flow direction, then the `el` lines.
- Lay out flow from left to right: heat source left, distribution (pump,
  valve) in the middle, consumers right, tanks below the distribution. Keep
  flow on top and return below, one horizontal pipe per circuit at the
  height of its ports. Place elements so that connected ports share an x or
  a y for straight pipes.
- `heatpump`, `ufh` and `buffer` with the same `h` have their ports at the
  same heights.
- `heatpump` contains the controller and charging pump: place no `pump` in
  its flow and no separate controller. Route `el` lines above the plan with
  `via` and let them enter the top of the heat pump at different x (at least
  0.5 units apart); `el` lines never run on top of each other.
- Domestic hot water uses `hygiene` or `combi`. On `combi`, hot-water
  loading uses `ww_vl` in and `ww_rl` back to the heat pump; heating loading
  uses `hz_vl` in and `rl` back (join `ww_rl` and `rl` with a `tee`); the
  heating circuit takes `hk_vl` and returns into `hk_rl`; place one sensor
  per zone on the east wall.
- Place `expansion` on a `tee` in the return before the heat pump
  (`rl mag.p -> j1`), below the pipe with `rot=180`.
- Place `separator` inline in the return before the heat pump, between the
  last `tee` and `wp.rl`; use `mirror`, not `rot=180`, for east-to-west flow
  so that the sludge pocket points down.
- Labels: put the ID in line 1 (`P1`, `T1`, `DV`) and the function in line
  2; use the same IDs in a parts list.
- Checklist: every circuit is closed (`vl` out, `rl` back); `valve3` label
  states which way serves what (`ab` from source to `a`/`b`, or `merge` in a
  return); sensors sit where the controller needs them (flow after heat
  source, return, tank, outdoor with `stem=0 text=TO`); every pump, valve
  and sensor outside the heat pump has an `el` line to it unless told
  otherwise; drinking water (`kw`, `ww`, `zirk`) never connects to heating
  water (`vl`, `rl`) except through the coil of `hygiene` or `combi`.
- Not drawable yet (report as missing if relevant, and ask before adding a
  plain element): safety valve, check valve, shut-off valves, mixer,
  immersion heater, brine circuit.
- Language: write labels in the language of the document, short, one term
  per concept (e.g. flow, return, diverter valve, hygiene tank, underfloor
  heating; German: Vorlauf, Rücklauf, Umschaltventil, Hygienespeicher,
  Fußbodenheizung). The `legend` texts are English and fixed, so omit
  `legend` on a page in another language."""

TYPE = DiagramType(
    "hydraulic", DOC, ELEMENTS, CONNECTIONS,
    groups=[GroupKind("area", "a room or site (boiler room, outdoors): a dashed frame around its members")],
    checks=CHECKS, example=EXAMPLE, guide=GUIDE, flags={"legend": "add a legend of the pipe kinds"},
    palette=PALETTE, styles=STYLES, families={"": "hydraulic", "el": "electrical"})
