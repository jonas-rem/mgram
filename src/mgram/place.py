# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Layered placer for box-and-arrow diagrams (D3), after Sugiyama.

A block is the diagram or a group; its units are its elements and its direct subgroups. Steps:

1. columns: per block, inner blocks first, cycles are broken in statement order and each unit takes
   the column after its predecessors (longest path); a `col` hint replaces the computed value;
2. order: barycentre sweeps order each layer; a group stays contiguous; a line that spans several
   layers takes a slot in each layer it passes;
3. rows: the order of the units of a block, from the sweeps; a `row` hint replaces the computed one;
4. coordinates: along the flow one column per layer, with gaps wide enough for line labels and
   frames; across the flow each block stacks its units in row order and pulls each towards its
   neighbours;
5. the router finds the lines' paths; the slots keep room for them.

All values are grid units."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .dsl import MgramError
from .text import width

GAP = 2.5  # minimum gap between two columns
SPACE = 1.5  # minimum gap between neighbours across the flow
PAD = 0.5  # frame padding, as in grid.frames
SWEEPS = 8
BACK = 0.5  # weight of a line against the flow when lines compete to run straight
LOOP = 1  # how far a line from an element to itself reaches out, as in route.loop

OPTIONS = {
    "col": "placer hint: column in the layout of its block (the diagram or its group), 0 first",
    "row": "placer hint: order across the flow in its block, smaller first; any number, e.g. 1.5",
}
FLAGS = {"vertical": "the placer lays the flow out from top to bottom (default: left to right)",
         "horizontal": "the placer lays the flow out from left to right (default: top to bottom)"}
MARKS = {(1, 0): "→", (-1, 0): "←", (0, 1): "↓", (0, -1): "↑"}

HELP = """\
Layout (placer)
  Without `at`, the placer lays the diagram out; each render recomputes it.
  {direction} A block is the diagram or a group; each element and each group
  sits in a cell of the block around it: `col` counts columns along the flow
  from 0, `row` orders the units across it (top to bottom: col counts rows
  from the top, row orders left to right).

  Direction: an element sits in the column after the elements that send to
  it, a source just before its first receiver.{reverse} Where lines form a
  cycle, a line keeps its direction unless it closes a cycle with the lines
  written before it, so write the main path first. {sinks}

  Hints: `col=N` and `row=N` on an element or a group replace the value that
  the placer computes; it computes the others, and always the gaps, frame
  sizes and routes. Empty columns close up, and a group spans as many
  columns of its block as it holds. A row only orders the units that share a
  column (row=0 first, row=1.5 between 1 and 2); across columns the lines
  decide, as the placer aligns each unit with a neighbour where it can.
  Common hints: row=0 on the element that should be on top, col=N+1 to move
  a unit after the unit in column N.

  Freeze: `mgram freeze FILE` writes col and row on each element and
  group and leaves the render as it is; then change single values, and the
  spacing follows. `at X,Y` on every element is the manual mode. `via` fixes
  a route that the router cannot find and stays the exception.

  Room for labels: the gap between two columns grows with the longest label
  of a line that crosses it, so a long label widens the diagram; a label sits
  on its line. Two lines between units of one column carry their labels
  beside them, which widens the column.

  Units: w, h and `at` use grid units of {grid} px. Findings give px of the
  SVG; --png scales by 1.5, so measure in the SVG or divide by 1.5.

  Findings: size: shorten the labels it names, change the direction, or use
  a larger size or a split. label-overlap, label-between: the fix names the
  crowded side; enlarge that element (h=, w=) or attach a line to another
  side (id.n). border, frame, crossings or a detour: freeze, then change the
  row or col of one element and render again."""


@dataclass
class Placement:
    """What a placer proposes, in grid units."""
    positions: dict  # element id -> (x, y)
    cells: dict = field(default_factory=dict)  # element or group id -> (col, row), for freeze


@dataclass
class Node:
    """An element, or the slot of a line in a layer it passes."""
    id: str
    layer: int
    along: float  # extent along the flow
    across: float
    chain: tuple  # enclosing groups, outermost first
    idx: int  # tie-break: rank in statement order, slots after all units


@dataclass
class Unit:
    """A unit of a block while it is packed across the flow."""
    lo: int  # first and last layer
    hi: int
    extent: float
    rel: dict = field(default_factory=dict)  # node id -> centre relative to the unit's start


def median(xs):
    xs = sorted(xs)
    return (xs[(len(xs) - 1) // 2] + xs[len(xs) // 2]) / 2


def unit_of(chain, v, block):
    """The unit of `block` that holds node v with enclosing groups `chain`, None if v lies outside."""
    if block is None:
        return chain[0] if chain else v
    if block not in chain:
        return None
    i = chain.index(block) + 1
    return chain[i] if i < len(chain) else v


# ---------------------------------------------------------------- 1. columns

def statement_order(units, edges):
    """Order in which each edge, in statement order, keeps its direction unless it closes a cycle with
    the edges kept before it; units without order between them keep theirs."""
    after = {u: set() for u in units}  # u -> units that must follow it

    def reaches(a, b):
        stack, seen = [a], {a}
        while stack:
            v = stack.pop()
            if v == b:
                return True
            stack += [w for w in after[v] if w not in seen and not seen.add(w)]
        return False

    for a, b in edges:
        if a != b and not reaches(b, a):
            after[a].add(b)
    order, left = [], list(units)
    while left:
        u = next(u for u in left if not any(u in after[v] for v in left))
        left.remove(u)
        order.append(u)
    return order


def layer_block(units, edges, span, hints, attached=None):
    """Local columns of the units of one block. A unit takes the column after its predecessors, a
    source the column before its first successor, an attached unit the column of its partner, a hint
    its own; then empty columns close up."""
    attached = {u: p for u, p in (attached or {}).items() if u in units and u not in hints}
    edges = [(a, b) for a, b in edges if a not in attached and b not in attached]
    order = statement_order([u for u in units if u not in attached], edges)
    rank = {u: n for n, u in enumerate(order)}
    preds, succs = {u: [] for u in units}, {u: [] for u in units}
    for a, b in edges:
        if a != b:
            a, b = (a, b) if rank[a] < rank[b] else (b, a)
            preds[b].append(a)
            succs[a].append(b)
    col = {}
    for u in order:
        col[u] = hints[u] if u in hints else max((col[p] + span[p] for p in preds[u]), default=0)
    for u in order:
        if u not in hints and not preds[u] and succs[u]:
            col[u] = min(col[s] for s in succs[u]) - span[u]
    col.update({u: col[p] for u, p in attached.items()})
    used = sorted({c for u in units for c in range(col[u], col[u] + span[u])})
    new = {c: n for n, c in enumerate(used)}
    return {u: new[col[u]] for u in units}


def columns(model, kids, sinks, hints, edges=None):
    """{unit: local column}, {unit: number of columns}, {attached sink: partner}, inner blocks first.
    A sink sits after the elements it exchanges flows with, or, when that is one element of its group,
    beside it. edges: (from, to) per connection, default a -> b."""
    col, span = {}, {}
    edges = edges or [(c.a.id, c.b.id) for c in model.connections]
    attached = {}
    for s in sinks:
        group = model.elements[s].group
        partners = {a if z == s else z for a, z in edges if s in (a, z)} - {s}
        if len(partners) == 1 and not partners & sinks and parent(model, min(partners)) == group:
            attached[s] = partners.pop()

    def block(b):
        for u in kids[b]:
            span[u] = 1
            if u in model.groups:
                block(u)
        es = []
        for a, z in edges:
            ua, uz = (unit_of(chain(model.groups, parent(model, v)), v, b) for v in (a, z))
            if ua and uz and ua != uz:
                es.append((uz, ua) if a in sinks and z not in sinks else (ua, uz))
        col.update(layer_block(kids[b], es, span, {u: hints[u][0] for u in kids[b] if hints[u][0] is not None},
                               attached))
        if b is not None:
            span[b] = max((col[u] + span[u] for u in kids[b]), default=1)

    block(None)
    return col, span, attached


# ---------------------------------------------------------------- 2. order

def sweep(nodes, links, groups, follow, order):
    """Per layer, the node ids in order: barycentre sweeps, alternately down and up, keep the order
    with the fewest crossings; then neighbours of one block swap while that removes crossings. A node
    sorts by the keys of its groups first, so that each group stays contiguous; follow: {node: node
    that it follows directly}."""
    n = max((v.layer for v in nodes.values()), default=-1) + 1
    links = [(a, b) for a, b in links if nodes[a].layer != nodes[b].layer]
    up = {v: [a for a, b in links if b == v] for v in nodes}
    dn = {v: [b for a, b in links if a == v] for v in nodes}
    layers = [[v for v in nodes if nodes[v].layer == k] for k in range(n)]
    pos = {}

    def reindex(row):
        for i, v in enumerate(row):
            pos[v] = i - (len(row) - 1) / 2

    def crossings(k):  # between layer k and k + 1
        es = [(pos[a], pos[b]) for a, b in links if nodes[a].layer == k]
        return sum((a - c) * (b - d) < 0 for i, (a, b) in enumerate(es) for c, d in es[i + 1:])

    for row in layers:
        reindex(row)
    best = (sum(map(crossings, range(n))), [list(row) for row in layers])
    for it in range(SWEEPS):
        gkey = group_keys(nodes, pos, groups, order)
        near, far = (up, dn) if it % 2 == 0 else (dn, up)
        for k in range(1, n) if it % 2 == 0 else range(n - 2, -1, -1):
            def key(v):
                bary = sum(pos[u] for u in near[v]) / len(near[v]) if near[v] else pos[v]
                tie = sum(pos[u] for u in far[v]) / len(far[v]) if far[v] else pos[v]
                return tuple(gkey[g] for g in nodes[v].chain) + ((bary, tie, nodes[v].idx),)
            row = sorted((v for v in layers[k] if v not in follow), key=key)
            for v in layers[k]:
                if v in follow:
                    row.insert(row.index(follow[v]) + 1, v)
            layers[k][:] = row
            reindex(layers[k])
        total = sum(map(crossings, range(n)))
        if total <= best[0]:
            best = (total, [list(row) for row in layers])
    layers = best[1]
    for row in layers:
        reindex(row)
    for _ in range(4):
        better = False
        for k, row in enumerate(layers):
            for i in range(len(row) - 1):
                if nodes[row[i]].chain != nodes[row[i + 1]].chain or row[i] in follow or row[i + 1] in follow:
                    continue
                before = crossings(k - 1) + crossings(k)
                row[i], row[i + 1] = row[i + 1], row[i]
                reindex(row)
                if crossings(k - 1) + crossings(k) < before:
                    better = True
                else:
                    row[i], row[i + 1] = row[i + 1], row[i]
                    reindex(row)
        if not better:
            break
    return layers, pos


def group_keys(nodes, pos, groups, order):
    """{group: (mean position of its nodes, inf, rank in statement order)}: on a tie in position a group
    follows the nodes, and comes before or after other groups in statement order."""
    out = {}
    for g in groups:
        ps = [pos[v] for v in nodes if g in nodes[v].chain]
        m = sum(ps) / len(ps) if ps else 0
        out[g] = (m, math.inf, order[g])
    return out


# ---------------------------------------------------------------- 3. rows

def block_order(b, kids, nodes, layers, pos, gkey, rows):
    """Units of block b across the flow: its elements and groups sorted by row (a hint first, then
    the computed rank), each followed by the slots that followed it in the sweeps."""
    reals = kids[b]
    key = {u: gkey[u] if u in gkey else (pos[u], math.inf, nodes[u].idx) for u in reals}
    rank = {u: n for n, u in enumerate(sorted(reals, key=key.get))}
    final = sorted(reals, key=lambda u: (rank[u] if rows.get(u) is None else rows[u], rows.get(u) is None,
                                         rank[u]))
    after = {}
    for row in layers:
        prev = None
        for v in row:
            u = unit_of(nodes[v].chain, v, b)
            if u is None:
                continue
            if u in kids[b]:
                prev = u
            elif u not in after.get(prev, []):
                after.setdefault(prev, []).append(u)
    out = after.get(None, [])
    for u in final:
        out += [u] + after.get(u, [])
    return out, {u: n for n, u in enumerate(final)}


# ---------------------------------------------------------------- 4. coordinates

def flat_room(labels, label_ext, down):
    """(gap, column width or 0) for the labelled lines between two units of one layer. A label sits on
    its line; the labels of two vertical lines sit beside them, one each side, which widens the
    column."""
    ext = [label_ext(lab) for lab in labels]
    gap = max(e[1] for e in ext) + 1.2
    return gap, 2 * max(e[0] for e in ext) + 1.6 if len(ext) > 1 and not down else 0

def pack(units, targets, sep):
    """Start of each unit across the flow. Units that share a layer keep their order with sep(k, m)
    between them: first stacked, then each moved in turn to the median of its targets as far as the
    others allow; last, for straight lines, the units with most lines first take the place that the
    others allow where most lines can run straight, those to units already placed counting double,
    then as centred on them as possible. targets(k, at) -> [(start for aligned centres, index of the
    neighbour's unit, slack: how far the start may differ for a straight line, weight of the line)]."""
    n = len(units)
    meets = [[m for m in range(n) if units[m].lo <= units[k].hi and units[k].lo <= units[m].hi] for k in range(n)]
    at = []
    for k, u in enumerate(units):
        at.append(max((at[m] + units[m].extent + sep(m, k) for m in meets[k] if m < k), default=0))

    def bounds(k):
        lo = max((at[m] + units[m].extent + sep(m, k) for m in meets[k] if m < k), default=-math.inf)
        return lo, min((at[m] - sep(k, m) - units[k].extent for m in meets[k] if m > k), default=math.inf)

    for it in range(10):
        for k in range(n) if it % 2 == 0 else range(n - 1, -1, -1):
            ts = [t[0] for t in targets(k, at)]
            if ts:
                lo, hi = bounds(k)
                at[k] = max(lo, min(hi, median(ts)))
    fixed = set()
    for k in sorted(range(n), key=lambda k: (-len(targets(k, at)), k)):
        lo, hi = bounds(k)
        ts = targets(k, at)

        def score(c):
            ok = [(t, m, wt) for t, m, s, wt in ts if abs(c - t) <= s + 0.01]
            return (-sum(wt * (1 + (m in fixed)) for _, m, wt in ok), sum(abs(c - t) for t, _, _ in ok),
                    abs(c - at[k]))

        cands = {max(lo, min(hi, c)) for t, _, s, _ in ts for c in (t - s, t, t + s)}
        if cands:
            at[k] = min(sorted(cands | {at[k]}), key=score)
        fixed.add(k)
    return at


def across(b, seq, kids, nodes, nbrs, room, gspan, glabel, weight, axis, shift):
    """Pack block b and its subgroups: (extent, {node id: centre relative to the block's start}).
    nbrs: {node: {neighbour: slack}}, see pack; weight: {(node, neighbour): weight}, default 1;
    room: {(node, node): gap} for nodes in one layer joined by a labelled line; axis: {node: the nodes
    aligned with it}, which form one unit with one centre; glabel(group): room for the frame label across the flow (extent at the start,
    minimum extent)."""
    units = []
    for u in seq[b]:
        if u in kids:  # a group
            h, rel = across(u, seq, kids, nodes, nbrs, room, gspan, glabel, weight, axis, shift)
            if rel:
                top, least = glabel(u)
                top += PAD + max(0, least - h - 2 * PAD) / 2
                units.append(Unit(*gspan[u], max(top + h + PAD, least), {v: top + c for v, c in rel.items()}))
        elif u in axis:
            if u == axis[u][0]:
                vs = [nodes[x] for x in axis[u]]
                ext = max(v.across for v in vs)
                units.append(Unit(min(v.layer for v in vs), max(v.layer for v in vs), ext,
                                  {x: ext / 2 for x in axis[u]}))
        else:
            v = nodes[u]
            units.append(Unit(v.layer, v.layer, v.across, {u: v.across / 2}))
    owner = {v: m for m, w in enumerate(units) for v in w.rel}

    def targets(k, at):
        return [(at[owner[x]] + units[owner[x]].rel[x] + shift.get((v, x), 0) - c, owner[x], s,
                 weight.get((v, x), 1))
                for v, c in units[k].rel.items() for x, s in nbrs[v].items() if x in owner and owner[x] != k]

    def sep(k, m):
        return max([SPACE] + [room.get((v, w), 0) for v in units[k].rel for w in units[m].rel])

    at = pack(units, targets, sep)
    if not units:
        return 0, {}
    low = min(at)
    return (max(a + u.extent for a, u in zip(at, units)) - low,
            {v: a + c - low for a, u in zip(at, units) for v, c in u.rel.items()})


def along(layers, nodes, paths, pairs, label_of, gspan, label_ext, glabel, down, end_room=None):
    """Start and width of each layer: a gap leaves room for the labels of the lines that cross it and
    for the frame borders that close and open there; a layer is as wide as the label of a frame
    around it alone. label_of(lines): (their labels, margin along the flow); glabel(group): room for
    the frame label along the flow (extent at the start, minimum extent)."""
    n = len(layers)
    widths = [max((nodes[v].along for v in row), default=0) for row in layers]
    for g, (lo, hi) in gspan.items():
        if lo == hi:
            widths[lo] = max(widths[lo], glabel(g)[1] - 2 * PAD)
    need = [0.0] * n
    for pair, path in paths.items():
        labels, margin = label_of(pairs[pair])
        k = nodes[path[0]].layer
        if len(path) == 2 and k != nodes[path[1]].layer:
            if labels:
                need[k] = max(need[k], max(label_ext(lab)[0] for lab in labels) + margin)
            if end_room:
                need[k] = max(need[k], end_room(pairs[pair], False))
        elif labels and k == nodes[path[1]].layer and flat_room(labels, label_ext, down)[1]:
            widths[k] = max(widths[k], flat_room(labels, label_ext, down)[1])
    start = [0.0]
    for k in range(n - 1):
        closing = max((sum(PAD for g in nodes[v].chain if gspan[g][1] == k) for v in layers[k]), default=0)
        opening = max((sum(PAD + glabel(g)[0] for g in nodes[v].chain if gspan[g][0] == k + 1)
                       for v in layers[k + 1]), default=0)
        start.append(start[k] + widths[k] + max(GAP, need[k]) + closing + opening)
    return start, widths


def spread(nodes, nbrs, pos, bars):
    """{(node, bar): offset of the node's centre from the bar's centre}: the neighbours on the fuller side
    of a bar stand side by side under it, in their order of the sweeps, as wide as the bar."""
    out = {}
    for x in bars:
        sides = ([w for w in nbrs[x] if nodes[w].layer > nodes[x].layer],
                 [w for w in nbrs[x] if nodes[w].layer < nodes[x].layer])
        side = sorted(max(sides, key=lambda ws: sum(nodes[w].across for w in ws)), key=pos.get)
        at = -(sum(nodes[w].across for w in side) + SPACE * (len(side) - 1)) / 2
        for w in side:
            out[(w, x)], out[(x, w)] = at + nodes[w].across / 2, -at - nodes[w].across / 2
            at += nodes[w].across + SPACE
    return out


# ---------------------------------------------------------------- shared lines

def shared_lines(model, dtype):
    """Connection indices per drawn line. Connections of a kind with `merge` between the same two
    elements share one line when they name the same sides (or none) and have no via, unless the flag
    separate is set."""
    out, at = [], {}
    for i, c in enumerate(model.connections):
        key = (c.kind, frozenset({(c.a.id, c.a.port), (c.b.id, c.b.port)}))
        if not dtype.connections[c.kind].merge or "separate" in model.flags or c.vias or c.a.id == c.b.id:
            key = None
        if key in at:
            out[at[key]].append(i)
            continue
        if key:
            at[key] = len(out)
        out.append([i])
    return out


def rows(parts):
    """Label of a shared line, a row per (label lines, direction mark or None): → after the label,
    the others before it."""
    out = []
    for lines, mark in parts:
        lines = list(lines)
        if lines and mark:
            k = -1 if mark == "→" else 0
            lines[k] = f"{mark} {lines[k]}" if k == 0 else f"{lines[k]} {mark}"
        out += lines
    return out


# ---------------------------------------------------------------- the placer

def parent(model, v):
    """The group around element or group v."""
    return model.elements[v].group if v in model.elements else model.groups[v].parent


def chain(groups, gid):
    """gid and the groups around it, outermost first."""
    out = []
    while gid:
        out.insert(0, gid)
        gid = groups[gid].parent
    return out


def blocks(model):
    """{block: [units in statement order]}; block None is the diagram."""
    kids = {None: [], **{g: [] for g in model.groups}}
    items = [(g.line, g.parent, g.id) for g in model.groups.values()]
    items += [(e.line, e.group, e.id) for e in model.elements.values()]
    for _, b, u in sorted(items):
        kids[b].append(u)
    return kids


def read_hints(model):
    """{unit: (col or None, row or None)}."""
    out = {}
    for u in list(model.elements.values()) + list(model.groups.values()):
        col, row = u.opts.get("col"), u.opts.get("row")
        try:
            col = None if col is None else int(col)
            row = None if row is None else float(row)
        except (TypeError, ValueError):
            col = -1
        if col is not None and col < 0:
            raise MgramError(f"{u.kind} {u.id}: col must be an integer >= 0 and row a number", u.line)
        out[u.id] = (col, row)
    return out


def layer_starts(kids, col, span, groups):
    """Global layer of each unit, and the first and last layer of each group."""
    start = {}

    def walk(b, s):
        for u in kids[b]:
            start[u] = s + col[u]
            if u in groups:
                walk(u, start[u])

    walk(None, 0)
    return start, {g: (start[g], start[g] + span[g] - 1) for g in groups}


def slots(model, lines, nodes, gspan, slot_size):
    """Lines between the same two elements form a pair, which takes a slot node in each layer between
    its ends: inside the frame of an end's group where that spans the layer. lines: connection indices
    per line. Adds the slots to nodes; -> ({pair: [line]}, {pair: node ids from the lower layer to the
    higher})."""
    groups, pairs, paths = model.groups, {}, {}
    for line in lines:
        c = model.connections[line[0]]
        if c.a.id != c.b.id and c.a.id in nodes and c.b.id in nodes:  # not a loop, not to a frame
            pairs.setdefault(next((p for p in pairs if set(p) == {c.a.id, c.b.id}), (c.a.id, c.b.id)), []).append(
                line)
    for pair, idx in pairs.items():
        a, b = sorted(pair, key=lambda v: nodes[v].layer)
        path, common = [a], tuple(x for x, y in zip(nodes[a].chain, nodes[b].chain) if x == y)
        for k in range(nodes[a].layer + 1, nodes[b].layer):
            inner = [x for x in nodes[a].chain + nodes[b].chain if gspan[x][0] <= k <= gspan[x][1]]
            deepest = max(inner, key=lambda x: len(chain(groups, x)), default=None)
            path.append(f"~{idx[0][0]}.{k}")
            nodes[path[-1]] = Node(path[-1], k, 0, slot_size(idx), tuple(chain(groups, deepest)) if deepest
                                   else common, len(nodes) + len(groups))
        paths[pair] = path + [b]
    return pairs, paths


def downward(model, dtype):
    """The flow runs from top to bottom."""
    return "vertical" in model.flags or (dtype.down and "horizontal" not in model.flags)


def layered(model, dtype, boxes, theme):
    """-> Placement. boxes: {element id: outline (x0, y0, x1, y1) around its anchor} in grid units."""
    g, down, groups = theme.grid, downward(model, dtype), model.groups

    def ext(w, h):  # (along the flow, across it)
        return (h, w) if down else (w, h)

    def label_ext(lines):
        return ext(max((width(s, theme.font_size) for s in lines), default=0) / g, len(lines) * theme.line_height / g)

    def flabel(gid):  # (width, height) of a frame label with its margins
        lines = groups[gid].label
        return ((max((width(s, theme.font_size, i == 0) for i, s in enumerate(lines)), default=-12) + 12) / g,
                len(lines) * theme.line_height / g)

    def both(line):  # a shared line in both directions
        return len({model.connections[i].a.id for i in line}) > 1

    def text(line):  # the label of a line, direction marks estimated
        return rows([(model.connections[i].label, "→" if both(line) else None) for i in line])

    def labels(lines):
        return [lab for lab in map(text, lines) if lab]

    def fwd(c):  # a connection along the flow
        a, b = (c.b.id, c.a.id) if dtype.connections[c.kind].reverse else (c.a.id, c.b.id)
        return nodes[a].layer < nodes[b].layer

    # 1. columns
    kids, hints = blocks(model), read_hints(model)
    sinks = {e.id for e in model.elements.values() if dtype.elements[e.kind].sink}
    edges = [(c.b.id, c.a.id) if dtype.connections[c.kind].reverse else (c.a.id, c.b.id) for c in model.connections]
    col, span, attached = columns(model, kids, sinks, hints, edges)
    start, gspan = layer_starts(kids, col, span, groups)

    # 2. order
    units = sorted([*model.groups.values(), *model.elements.values()], key=lambda u: u.line)
    order = {u.id: n for n, u in enumerate(units)}
    nodes = {v: Node(v, start[v], *ext(boxes[v][2] - boxes[v][0], boxes[v][3] - boxes[v][1]),
                     tuple(chain(groups, e.group)), order[v]) for v, e in model.elements.items()}
    for c in model.connections:  # a loop beside its element, across the flow; the element stays centred
        if c.a.id == c.b.id and c.a.id in nodes:
            nodes[c.a.id].across += 2 * (LOOP + 0.5 + (label_ext(c.label)[1] if c.label else 0))
    pairs, paths = slots(model, shared_lines(model, dtype), nodes, gspan,
                         lambda lines: sum(max(1, label_ext(text(line))[1]) if down else 1 for line in lines))
    links = [(u, w) for p in paths.values() for u, w in zip(p, p[1:])]
    layers, pos = sweep(nodes, links, groups, {s: p for s, p in attached.items() if nodes[s].layer == nodes[p].layer},
                        order)

    # 3. rows
    gkey, seq, rank = group_keys(nodes, pos, groups, order), {}, {}
    for b in kids:
        seq[b], r = block_order(b, kids, nodes, layers, pos, gkey, {u: hints[u][1] for u in kids[b]})
        rank.update(r)

    # 4. coordinates
    bars = {v for v, e in model.elements.items() if dtype.elements[e.kind].span}

    def reach(v):  # how far a port may move from the middle, as route.reach for a round outline
        return 0 if v.startswith("~") or v in bars else 0.3 * nodes[v].across

    nbrs = {v: {} for v in nodes}  # the more lines a pair has, the less its ends may move apart
    for pair, path in paths.items():
        for v, w in zip(path, path[1:]):
            nbrs[v][w] = nbrs[w][v] = max(0, reach(v) + reach(w) - (len(pairs[pair]) - 1))
    # the main path stays straight: a line that only runs against the flow yields to the others
    weight = {}
    for pair, path in paths.items():
        if not any(fwd(model.connections[i]) for line in pairs[pair] for i in line):
            for v, w in zip(path, path[1:]):
                weight[(v, w)] = weight[(w, v)] = BACK
    from .registry import HEADS

    def end_room(idx, across_axis):
        """Minimum gap (in grid units) for from=/to= end labels on lines in `idx`."""
        horiz = down if across_axis else not down
        best = 0.0
        for line in idx:
            for i in line:
                c = model.connections[i]
                ck = dtype.connections[c.kind]
                reaches = [((HEADS[shape][0] if shape else 0) + 4
                            + (width(str(c.opts[opt]), theme.font_size) if horiz else theme.line_height))
                           for opt, shape in (("from", ck.tail), ("to", ck.head)) if opt in c.opts]
                if reaches:
                    need_px = sum(reaches) if across_axis else max(reaches)
                    best = max(best, need_px / g + 0.6)
        return best

    room = {}  # a line within a layer needs room for its label and end labels
    for (a, b), idx in pairs.items():
        if nodes[a].layer == nodes[b].layer:
            gap = max(flat_room(labels(idx), label_ext, down)[0] if labels(idx) else 0, end_room(idx, True))
            if gap:
                room[(a, b)] = room[(b, a)] = gap
    def top(gid):  # the frame label above the members: room before them, as in grid.frames
        return flabel(gid)[1] + (0.5 if down and groups[gid].label else 0), 0

    def wide(gid):  # the frame is at least as wide as its label
        return 0, flabel(gid)[0]

    axis = {}
    for ids, n in model.aligns:
        layers_of = [nodes[i].layer for i in ids]
        if len(set(layers_of)) < len(ids):
            a, b = next((x, y) for x in ids for y in ids if x != y and nodes[x].layer == nodes[y].layer)
            raise MgramError(f"align: {a} and {b} share a column, so they cannot share an axis; "
                                 f"give one of them another col=", n)
        first = min(ids, key=lambda i: next(k for k, u in enumerate(seq[parent(model, i)]) if u == i))
        axis.update({i: [first] + [x for x in ids if x != first] for i in ids})
    cross = across(None, seq, kids, nodes, nbrs, room, gspan, wide if down else top, weight, axis,
                   spread(nodes, nbrs, pos, bars))[1]
    def label_of(lines):  # a line with two heads leaves more room
        return labels(lines), 1.2 + 0.4 * any(map(both, lines))

    lstart, widths = along(layers, nodes, paths, pairs, label_of, gspan, label_ext, top if down else wide, down,
                           end_room)

    # positions on the half grid, the outline starting at 2,2
    mid = [s + w / 2 for s, w in zip(lstart, widths)]
    lmin = min((mid[nodes[v].layer] - nodes[v].along / 2 for v in model.elements), default=0)
    cmin = min((cross[v] - nodes[v].across / 2 for v in model.elements), default=0)
    out = {}
    for v in model.elements:
        x0, y0, x1, y1 = boxes[v]
        l, c = round((mid[nodes[v].layer] - lmin + 2) * 2) / 2, round((cross[v] - cmin + 2) * 2) / 2
        x, y = (c, l) if down else (l, c)
        out[v] = (x - (x0 + x1) / 2, y - (y0 + y1) / 2)
    return Placement(out, {u: (col[u], rank[u]) for u in col})
