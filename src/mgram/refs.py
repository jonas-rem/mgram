# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Element map: the id and the references (option ref=A,B) of each statement, for links and hit testing."""
from __future__ import annotations

from dataclasses import dataclass, replace

from .dsl import MgramError

REF = {"ref": "references for links and the element map, comma-separated: ref=FLW_NOR,REQ_12; not drawn"}


@dataclass(frozen=True)
class Unit:
    id: str  # DSL id; a connection: a->b as written, a repeated one a->b#2
    kind: str  # element, group or connection
    refs: tuple = ()
    ends: tuple = ()  # a connection: the ids at its ends
    conn_kind: str = ""  # a connection: DSL connection kind (e.g. flow, power)


def refs(u):
    v = u.opts.get("ref")
    if v is True:
        raise MgramError("ref needs a value: ref=A or ref=A,B", u.line)
    return tuple(dict.fromkeys(r for r in (v or "").split(",") if r))


def units(model, scene=None):
    """Source line -> Unit of each element, group and connection. A connection drawn on the line of
    another one adds its refs to that line's unit, so that the shared line links by all of them."""
    out = {e.line: Unit(e.id, "element", refs(e)) for e in model.elements.values()}
    out.update({g.line: Unit(g.id, "group", refs(g)) for g in model.groups.values()})
    seen = {}
    for c in model.connections:
        i = f"{c.a}->{c.b}"
        seen[i] = seen.get(i, 0) + 1
        out[c.line] = Unit(i + (f"#{seen[i]}" if seen[i] > 1 else ""), "connection", refs(c), (c.a.id, c.b.id), c.kind)
    if scene is None:
        return out
    drawn = {w.line: w for w in scene.lines}
    for line, u in list(out.items()):
        if u.ends and u.refs and line not in drawn:
            host = next((w.line for w in scene.lines if w.kind == u.conn_kind and set(w.ends) == set(u.ends)
                         and w.line in out), None)
            if host is not None:
                h = out[host]
                out[host] = replace(h, refs=tuple(dict.fromkeys(h.refs + u.refs)))
    return out


def elements(scene):
    """[{id, refs, kind, bbox: [x, y, w, h]}] in SVG user units, in source order; a connection adds
    points, its polyline. bbox encloses outline, frame, line and labels of the statement.
    A connection that shares the line of another one gets that line."""
    boxes, points = {}, {}
    for w in scene.lines:
        points.setdefault(w.line, w.pts)
        xs, ys = [p[0] for p in w.pts], [p[1] for p in w.pts]
        boxes.setdefault(w.line, []).append((min(xs), min(ys), max(xs), max(ys)))
    for m in scene.elements + scene.frames + scene.labels:
        boxes.setdefault(m.line, []).append(m.box)
    out = []
    for line, u in sorted(scene.units.items()):
        if line not in boxes and u.ends:
            line = next((w.line for w in scene.lines if w.kind == u.conn_kind and set(w.ends) == set(u.ends)), line)
        if line not in boxes:
            continue
        bs = boxes[line]
        x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
        x1, y1 = max(b[2] for b in bs), max(b[3] for b in bs)
        e = dict(id=u.id, refs=list(u.refs), kind=u.kind,
                 bbox=[round(x0, 1), round(y0, 1), round(x1 - x0, 1), round(y1 - y0, 1)])
        if u.kind == "connection" and line in points:
            e["points"] = [[round(x, 1), round(y, 1)] for x, y in points[line]]
        out.append(e)
    return out


def claim(items, line):
    """Give the primitives without a source line the line `line`, so that they join its <g data-id>."""
    for p in items:
        if p.line is None:
            p.line = line
