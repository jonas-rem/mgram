# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Orthogonal routing between ports, and auto ports on the sides of an outline. Pixels."""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from heapq import heappop, heappush

from .geometry import collinear, crossing, gap, horizontal, inset, overlap, seg_box, seg_hits, seg_hits_ellipse
from .labels import label_size
from .place import LOOP
from .scene import Polyline

SIDES = ("n", "e", "s", "w")


def centre(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


# ---------------------------------------------------------------- auto ports

def facing(box, t, prefer):
    """Side of box that faces point t; prefer "h" or "v" decides for a diagonal t."""
    (x, y), (cx, cy) = t, centre(box)
    out_x, out_y = not box[0] <= x <= box[2], not box[1] <= y <= box[3]
    if out_x or out_y:
        horiz = out_x and (prefer == "h" or not out_y)
    else:
        horiz = abs(x - cx) * (box[3] - box[1]) >= abs(y - cy) * (box[2] - box[0])
    if horiz:
        return "e" if x > cx else "w"
    return "s" if y > cy else "n"


def reach(p, side, grid):
    """How far an auto port may move from the middle of a side."""
    x0, y0, x1, y1 = p.box
    half = (y1 - y0 if side in "ew" else x1 - x0) / 2
    return 0.6 * half if p.sym.round else half - min(grid / 2, half / 3)


def side_point(p, side, off):
    x0, y0, x1, y1 = p.box
    (cx, cy), hw, hh = centre(p.box), (x1 - x0) / 2, (y1 - y0) / 2
    if side in "ew":
        d = hw * math.sqrt(max(0, 1 - (off / hh) ** 2)) if p.sym.round else hw
        return cx + (d if side == "e" else -d), cy + off
    d = hh * math.sqrt(max(0, 1 - (off / hw) ** 2)) if p.sym.round else hh
    return cx + off, cy + (d if side == "s" else -d)


def spread(ideal, pitch, half, sep):
    """Offsets near the sorted ideal offsets, within +-half, in the same order: ideals closer than sep
    (room for a label between two lines) form a block, which spaces its offsets by pitch."""
    blocks = []  # [sum of ideals, count]

    def extent(b):
        r = (b[1] - 1) * pitch / 2
        c = max(-half + r, min(half - r, b[0] / b[1]))
        return c - r, c + r

    for x in ideal:
        blocks.append([x, 1])
        while len(blocks) > 1 and extent(blocks[-1])[0] < extent(blocks[-2])[1] + sep - 0.01:
            s, n = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += n
    return [extent(b)[0] + k * pitch for b in blocks for k in range(b[1])]


def straight(e, o, grid):
    """Where along their facing sides auto ends e and o meet in a straight line: at the port of o once
    it has one, else at the middle of the narrower outline, as near as both reaches allow; None if they
    do not overlap."""
    if not o.auto or {e.side, o.side} not in ({"n", "s"}, {"e", "w"}):
        return None
    ax = 0 if e.side in "ns" else 1
    spans = [(centre(p.box)[ax] - reach(p, s, grid), centre(p.box)[ax] + reach(p, s, grid))
             for p, s in ((e.el, e.side), (o.el, o.side))]
    lo, hi = max(a for a, _ in spans), min(b for _, b in spans)
    want = o.pt[ax] if o.pt else centre(min((e.el, o.el), key=lambda p: p.box[ax + 2] - p.box[ax]).box)[ax]
    return max(lo, min(hi, want)) if lo <= hi else None


def attach(conns, grid, prefer):
    """Auto ports: each end takes the side that faces its first via or the other end. A side with less
    than 3/4 grid unit per end hands those whose other end lies beyond a corner to the neighbouring
    side. The ends on a side keep the order of the directions to their other ends, so that a line that
    turns early does not cross one that runs far first, keep a pitch that leaves room for a label
    between two lines, and move as close to the other end as that allows, two facing ends to one
    coordinate (see straight). A second pass uses the ports of the first."""
    sides = {}  # (element id, side) -> [(end, other end, via or None, free)]
    loops = [r for r in conns if loop(r)]
    for r in conns:
        if r in loops:
            continue
        for e, o, via in ((r.a, r.b, r.vias[:1]), (r.b, r.a, r.vias[-1:])):
            if e.auto:
                free = e.free = e.side is None and not via
                e.side = e.side or facing(e.el.box, via[0] if via else centre(o.el.box), prefer)
                e.pt = None
                sides.setdefault((e.el.id, e.side), []).append((e, o, via[0] if via else None, free))
    for r in loops:  # both ends on the named side, else on the side across the flow with the fewest ends
        side = r.a.side or r.b.side or min("ew" if prefer == "v" else "ns",
                                           key=lambda k: len(sides.get((r.a.el.id, k), [])))
        r.a.side = r.b.side = side
        sides.setdefault((r.a.el.id, side), []).extend([(r.a, r.b, None, False), (r.b, r.a, None, False)])
    for (_, side), ends in list(sides.items()):
        p = ends[0][0].el
        if len(ends) < 2 or 2 * reach(p, side, grid) / (len(ends) - 1) >= 0.75 * grid:
            continue
        ax = 1 if side in "ew" else 0
        for q in [q for q in ends if q[3]]:
            c = centre(q[1].el.box)[ax]
            if not p.box[ax] <= c <= p.box[ax + 2]:
                ends.remove(q)
                q[0].side = ("n" if c < p.box[1] else "s") if ax else ("w" if c < p.box[0] else "e")
                sides.setdefault((p.id, q[0].side), []).append(q)
    for _ in range(2):
        for (_, side), ends in sides.items():
            if not ends:
                continue
            p, ax = ends[0][0].el, 1 if side in "ew" else 0
            other = [endpoint(o)[0] if o.pt or o.port else centre(o.el.box) for _, o, _, _ in ends]
            towards = [via or o for (_, _, via, _), o in zip(ends, other)]
            target = [t[ax] if via or (s := straight(e, o, grid)) is None else s
                      for (e, o, via, _), t in zip(ends, towards)]
            mid, out = centre(p.box), NORMAL[side][1 - ax]
            angle = [math.atan2(t - mid[ax], out * (w[1 - ax] - mid[1 - ax])) for t, w in zip(target, towards)]
            order = sorted(range(len(ends)), key=lambda k: (angle[k], other[k][ax], k))
            half = reach(p, side, grid)
            pitch = min(1.5 * grid, 2 * half / max(1, len(ends) - 1))
            c = mid[ax]
            offs = spread([target[k] - c for k in order], pitch, half, min(pitch, grid))
            h = grid / 2  # on the half grid if the middle is, rounded towards the middle
            snapped = [math.copysign(math.floor(abs(o) / h + 0.5 - 1e-6) * h, o) for o in offs]
            edge = (p.box[ax + 2] - p.box[ax]) / 2  # a snapped end stays on the outline
            if abs(c / h - round(c / h)) < 0.01 and all(abs(o) < edge - 0.01 for o in snapped) and all(
                    b - a > min(pitch, grid) - 0.01 for a, b in zip(snapped, snapped[1:])):
                offs = snapped
            for k, off in zip(order, offs):
                ends[k][0].pt = side_point(p, side, off)


# ---------------------------------------------------------------- routing

def leg(cur, t, fa, la, grid, cost=lambda pts: 0):
    """Orthogonal points from cur to t; fa/la: axis ('h'/'v') of the first/last segment or None.

    A middle segment takes the grid line nearest the middle at the lowest cost(points from cur to t)."""
    (x0, y0), (x1, y1) = cur, t
    if abs(x0 - x1) < 0.5 or abs(y0 - y1) < 0.5:
        return [t]
    fa = fa or ({"h": "v", "v": "h"}[la] if la else "h")
    la = la or ("v" if fa == "h" else "h")
    if fa != la:
        return [(x1, y0) if fa == "h" else (x0, y1), t]
    if fa == "h":
        m = middle(x0, x1, grid, lambda m: cost([cur, (m, y0), (m, y1), t]))
        return [(m, y0), (m, y1), t]
    m = middle(y0, y1, grid, lambda m: cost([cur, (x0, m), (x1, m), t]))
    return [(x0, m), (x1, m), t]


def middle(a, b, grid, cost):
    m0 = round((a + b) / grid) * grid / 2
    lo, hi = sorted((a, b))
    cands = [m0 + k // 2 * grid / 2 * (1 if k % 2 else -1) for k in range(1, int((hi - lo) / grid) * 2 + 2)]
    return min([m for m in cands if lo < m < hi] or [m0], key=cost)


def to_box(cur, box, fa):
    (x, y), (x0, y0, x1, y1) = cur, box
    if x0 <= x <= x1 and not y0 <= y <= y1:
        return [(x, y0 if y < y0 else y1)]
    if y0 <= y <= y1 and not x0 <= x <= x1:
        return [(x0 if x < x0 else x1, y)]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if fa == "h":
        return [(cx, y), (cx, y0 if y < y0 else y1)]
    return [(x, cy), (x0 if x < x0 else x1, cy)]


def endpoint(e):
    """(point, axis of the line there or None) of a connection end."""
    if e.auto:
        return e.pt, ("h" if e.side in "ew" else "v")
    if e.port is None:
        return (e.el.x, e.el.y), None
    x, y, nx, ny = e.el.port(e.port)
    return (x, y), ("h" if nx else "v")


def simplify(pts):
    out = [pts[0]]
    for q in pts[1:]:
        if math.dist(q, out[-1]) < 0.5:
            continue
        if len(out) >= 2 and collinear(out[-2], out[-1], q):
            out[-1] = q
        else:
            out.append(q)
    return out


def route(r, grid, cost=lambda pts: 0):
    start, fa = endpoint(r.a)
    pts = [start]
    for v in r.vias:
        pts += leg(pts[-1], v, fa if len(pts) == 1 else None, None, grid)
    if r.b.edge:
        last = None if len(pts) == 1 else ("h" if abs(pts[-1][1] - pts[-2][1]) < 0.5 else "v")
        pts += to_box(pts[-1], r.b.el.box, fa if len(pts) == 1 else last)
    else:
        stop, la = endpoint(r.b)
        pts += leg(pts[-1], stop, fa if len(pts) == 1 else None, la, grid, cost)
    r.pts = simplify(pts)


def route_ports(layout, routes):
    """Lines between fixed ports: via points first. A free middle segment keeps clear of elements and
    other lines and crosses as few lines as it can. If a line finds no free one, all lines are routed
    again, now with all others known."""
    g, space = layout.theme.grid, layout.theme.min_space
    boxes = [(inset(p.box, 1.5), seg_hits_ellipse if p.sym.round else seg_hits) for p in layout.elements.values()]
    routes = sorted(routes, key=lambda r: not r.vias)
    taken = []

    def near(a, b, c, d):  # on top, side by side or end to end (looks like a junction)
        return overlap(a, b, c, d) or (horizontal(a, b) == horizontal(c, d) and not {a, b} & {c, d}
                                       and gap(seg_box(a, b), seg_box(c, d)) < space)

    def cost(pts):
        segs = list(zip(pts, pts[1:]))
        if any(hit(a, b, x) for a, b in segs for x, hit in boxes) or any(
                near(a, b, c, d) for a, b in segs for c, d in taken):
            return math.inf
        return sum(bool(crossing(a, b, c, d)) for a, b in segs for c, d in taken)

    for _ in range(3):
        stuck = False
        for r in routes:
            taken[:] = [s for q in layout.connections if q is not r for s in zip(q.pts, q.pts[1:])]
            route(r, g, cost)
            stuck |= cost(r.pts) == math.inf
        if not stuck:
            break


# ---------------------------------------------------------------- search on the half grid

NORMAL = {"e": (1, 0), "s": (0, 1), "w": (-1, 0), "n": (0, -1)}
DIRS = list(NORMAL.values())


def coords(lo, hi, half, extra):
    """Coordinates of the half-grid lines from lo to hi and of the extra points, and their index; an
    extra point closer than 0.5 to a line takes that line, so that no path turns back on itself."""
    out, same = [k * half for k in range(math.floor(lo / half), math.ceil(hi / half) + 1)], {}
    for v in sorted({round(v, 2) for v in extra}):
        i = bisect_left(out, v)
        u = min(out[max(0, i - 1):i + 1], key=lambda u: abs(u - v))
        if abs(u - v) < 0.5:
            same[v] = u
        else:
            out.insert(i, v)
    index = {v: i for i, v in enumerate(out)}
    return out, {**index, **{v: index[u] for v, u in same.items()}}


class Lattice:
    """Half-grid lines plus the lines through extra points, such as stubs; points inside an element are
    blocked. Lines that are already routed and frame borders are kept per point and axis. A point
    (i, j) is the flat index i * len(ys) + j into byte arrays."""

    def __init__(self, layout, extra, keep=()):
        """keep: boxes that lines keep out of, such as a loop with its label."""
        g, self.space = layout.theme.grid, layout.theme.min_space
        boxes = [p.box for p in layout.elements.values()] + [f[0] for f in layout.frames]
        x0, y0 = min(b[0] for b in boxes) - 2 * g, min(b[1] for b in boxes) - 2 * g
        x1, y1 = max(b[2] for b in boxes) + 2 * g, max(b[3] for b in boxes) + 2 * g
        self.xs, self.ix = coords(x0, x1, g / 2, [x for x, _ in extra])
        self.ys, self.iy = coords(y0, y1, g / 2, [y for _, y in extra])
        self.ny = ny = len(self.ys)
        self.size = n = len(self.xs) * ny
        self.blocked, self.snug = bytearray(n), bytearray(n)  # inside an element; close to one
        for p in layout.elements.values():
            for m, out in ((5, self.blocked), (2 * g, self.snug)):
                bx0, by0, bx1, by1 = p.box
                cx, cy, a, b = (bx0 + bx1) / 2, (by0 + by1) / 2, (bx1 - bx0) / 2 + m, (by1 - by0) / 2 + m
                for i in range(bisect_left(self.xs, cx - a), bisect_right(self.xs, cx + a)):
                    for j in range(bisect_left(self.ys, cy - b), bisect_right(self.ys, cy + b)):
                        if not p.sym.round or ((self.xs[i] - cx) / a) ** 2 + ((self.ys[j] - cy) / b) ** 2 < 1:
                            out[i * ny + j] = 1
        for bx0, by0, bx1, by1 in [inset(lab.box, -3) for _, _, lab in layout.frames if lab] + list(keep):
            for i in range(bisect_left(self.xs, bx0), bisect_right(self.xs, bx1)):
                for j in range(bisect_left(self.ys, by0), bisect_right(self.ys, by1)):
                    self.blocked[i * ny + j] = 1
        self.border = (bytearray(n), bytearray(n))  # axis 0 (horizontal), 1 (vertical): near a frame border
        for (fx0, fy0, fx1, fy1), *_ in layout.frames:
            for a, b in (((fx0, fy0), (fx1, fy0)), ((fx0, fy1), (fx1, fy1)), ((fx0, fy0), (fx0, fy1)),
                         ((fx1, fy0), (fx1, fy1))):
                self.mark(self.border, a, b, self.space + 2)

    def idx(self, pt):
        return self.ix[round(pt[0], 2)] * self.ny + self.iy[round(pt[1], 2)]

    def mark(self, maps, a, b, near):
        """Points within `near` of segment a-b, in the map of its axis: value 1 on it, 2 beside it."""
        h = abs(a[1] - b[1]) < 0.5
        lo, hi = sorted((a[0], b[0]) if h else (a[1], b[1]))
        c = a[1] if h else a[0]
        along, across = (self.xs, self.ys) if h else (self.ys, self.xs)
        m = maps[0 if h else 1]
        for i in range(bisect_left(along, lo - 0.01), bisect_right(along, hi + 0.01)):
            for j in range(bisect_left(across, c - near + 0.01), bisect_right(across, c + near - 0.01)):
                k = i * self.ny + j if h else j * self.ny + i
                if abs(across[j] - c) < 0.5:
                    m[k] = 1
                elif not m[k]:
                    m[k] = 2

    def lines(self, routes):
        maps = (bytearray(self.size), bytearray(self.size))
        for r in routes:
            for a, b in zip(r.pts, r.pts[1:]):
                self.mark(maps, a, b, self.space)
        return maps


def bends(p, d, goal, gdir):
    """Fewest bends from p, heading d, to goal, arriving heading gdir, without obstacles."""
    (rx, ry), (dx, dy), (ax, ay) = (goal[0] - p[0], goal[1] - p[1]), d, gdir
    ahead = rx * dx + ry * dy > -0.01
    if d == gdir:
        return 0 if ahead and abs(rx * dy - ry * dx) < 0.01 else 2
    if (dx, dy) == (-ax, -ay):
        return 2
    return 1 if ahead and rx * ax + ry * ay > 0.01 else 3


def search(lat, taken, start, sdir, goal, gdir, grid, limit=math.inf):
    """Cheapest orthogonal path on the lattice from start, leaving in direction sdir, to goal,
    arriving in direction gdir, and its cost; None if there is none or each costs more than limit.
    Cost: length, bends, crossings, running beside another line or along a frame border, and a
    little for running close to an element, which keeps the middle of a passage free for the next
    line. A* with length and bends as the estimate; a state is 4 * point + direction."""
    bend, cross, close = grid, 2 * grid, 10 * grid
    xs, ys, ny, nx = lat.xs, lat.ys, lat.ny, len(lat.xs)
    blocked, snug, (t0, t1), (b0, b1) = lat.blocked, lat.snug, taken, lat.border
    s0, goal_s = 4 * lat.idx(start) + DIRS.index(sdir), 4 * lat.idx(goal) + DIRS.index(gdir)
    gx, gy = goal
    limit += 1e-6
    heap, best, prev = [(0, 0, s0)], {s0: 0}, {}
    while heap:
        f, c, s = heappop(heap)
        if f > limit:
            return None
        if s == goal_s:
            path = []
            while s is not None:
                k = s >> 2
                path.append((xs[k // ny], ys[k % ny]))
                s = prev.get(s)
            return path[::-1], c
        if c > best.get(s, math.inf):
            continue
        k, d = s >> 2, s & 3
        i, j = divmod(k, ny)
        for nd in range(4):
            if nd == d ^ 2:
                continue
            if nd & 1:  # vertical: s or n
                nj = j + 1 if nd == 1 else j - 1
                if not 0 <= nj < ny:
                    continue
                ni, nk, same, other, bd = i, k + nj - j, t1, t0, b1
                step = abs(ys[nj] - ys[j])
            else:
                ni = i + 1 if nd == 0 else i - 1
                if not 0 <= ni < nx:
                    continue
                nj, nk, same, other, bd = j, k + (ni - i) * ny, t0, t1, b0
                step = abs(xs[ni] - xs[i])
            if blocked[nk]:
                continue
            cost = c + step + (bend if nd != d else 0)
            if same[nk] and same[k]:
                cost += close
            if other[nk] == 1:
                cost += cross + (close if nd != d else 0)
            if bd[nk] and bd[k]:
                cost += grid
            if snug[nk]:
                cost += step / 10
            ns = 4 * nk + nd
            if cost < best.get(ns, math.inf):
                best[ns] = cost
                prev[ns] = s
                x, y = xs[ni], ys[nj]
                heappush(heap, (cost + abs(x - gx) + abs(y - gy) + bend * bends((x, y), DIRS[nd], goal, gdir),
                                cost, ns))
    return None


def stub(pt, side, grid):
    """The point where a line from port pt leaves the outline's neighbourhood, direction outwards."""
    (x, y), (nx, ny) = pt, NORMAL[side]
    return (round(x + nx * grid / 2, 2), round(y + ny * grid / 2, 2)), (nx, ny)


def loop(r):
    """A line from an element to itself without via points: a loop on one side."""
    return r.a.el is r.b.el and r.a.auto and r.b.auto and not r.vias


def route_free(layout, routes):
    """Lines between auto ports: each takes the cheapest path on the lattice, through its via points;
    shorter lines first, then all again with all others known. A loop reaches LOOP grid units out."""
    g, keep = layout.theme.grid, []
    for r in [r for r in routes if loop(r)]:
        routes.remove(r)
        (nx, ny), (p, q) = NORMAL[r.a.side], (r.a.pt, r.b.pt)
        o = max(p[0] * nx + p[1] * ny, q[0] * nx + q[1] * ny) + LOOP * g  # the outer end of a round outline

        def out(t):
            return (o * nx if nx else t[0], o * ny if ny else t[1])
        r.pts = [p, out(p), out(q), q]
        w, h = label_size(r.conn.label, layout.theme, False) if r.conn.label else (0, 0)
        reach = LOOP * g + 8 + (w if nx else h) + layout.theme.min_space  # past the label beside the loop
        (x0, x1), (y0, y1) = sorted((p[0], q[0])), sorted((p[1], q[1]))
        keep.append((min(x0, x0 + nx * reach), min(y0, y0 + ny * reach) - (h / 2 if nx else 0),
                     max(x1, x1 + nx * reach), max(y1, y1 + ny * reach) + (h / 2 if nx else 0)))
    if not routes:
        return
    ends = {id(r): tuple((e.pt, *stub(e.pt, e.side, g)) for e in (r.a, r.b)) for r in routes}
    extra = [p for a, b in ends.values() for p in (a[1], b[1])] + [v for r in routes for v in r.vias]
    lat = Lattice(layout, extra, keep)
    order = sorted(routes, key=lambda r: math.dist(r.a.pt, r.b.pt))
    for _ in range(2):
        for r in order:
            (p, sa, da), (q, sb, db) = ends[id(r)]
            taken = lat.lines(q2 for q2 in layout.connections if q2 is not r and q2.pts)
            pts, cur, d = [p], sa, da
            for t in r.vias + [sb]:
                last = t is sb
                seg = None
                for nd in ([(-db[0], -db[1])] if last else DIRS):
                    s = (search(lat, taken, cur, d, t, nd, g) or [None])[0]
                    if s and (seg is None or len(s) < len(seg)):
                        seg = s
                    if last:
                        break
                if seg is None:  # no free path: an orthogonal one, which the checks report
                    seg = [cur] + leg(cur, t, "h" if d[0] else "v", None, g)
                pts += seg
                cur = t
                d = (0, 0) if len(seg) < 2 else ((seg[-1][0] > seg[-2][0]) - (seg[-1][0] < seg[-2][0]),
                                                  (seg[-1][1] > seg[-2][1]) - (seg[-1][1] < seg[-2][1]))
            r.pts = simplify(pts + [q])
    straighten(layout, order, extra, keep)
    for r in order:
        square(r)


def square(r):
    """A port takes the lattice line of its stub, which coords may have moved by up to 0.5."""
    for e, k, n in ((r.a, 0, 1), (r.b, -1, -2)):
        p, q, ax = r.pts[k], r.pts[n], AXIS[e.side]
        if 0 < abs(p[ax] - q[ax]) < 0.5:
            e.pt = r.pts[k] = (q[0], p[1]) if ax == 0 else (p[0], q[1])
    r.pts = simplify(r.pts)


# ---------------------------------------------------------------- fewer corners

OPPOSITE = {"n": "s", "s": "n", "e": "w", "w": "e"}
AXIS = {"n": 0, "s": 0, "e": 1, "w": 1}  # the coordinate that changes along a side


def dividers(p, ax):
    """Where the lines between the compartments of p cross its sides along axis ax."""
    if not p.sym.texts:
        return []
    ends = [[p.tf(*t) for t in q.pts] for q in p.sym.prims if isinstance(q, Polyline) and q.cls == "line"]
    return sorted(a[ax] for a, b in ends if abs(a[ax] - b[ax]) < 0.01)


def mid(p, side, grid):
    """The middle of a side; on a box with compartments, of the compartment that holds the middle of
    the box, the larger one if a divider runs within a quarter grid unit of it."""
    ax, c = AXIS[side], centre(p.box)[AXIS[side]]
    cuts = [p.box[ax], *dividers(p, ax), p.box[ax + 2]]
    return max((b - a, (a + b) / 2) for a, b in zip(cuts, cuts[1:]) if a - grid / 4 <= c <= b + grid / 4)[1]


def spots(e, grid):
    """(side, point) an auto end may take: the middle and the half grid within reach of its side, and of
    the neighbouring sides if attach chose the side; not within a quarter grid unit of a divider."""
    p, h, out = e.el, grid / 2, []
    for s in [e.side] + ([k for k in SIDES if k not in (e.side, OPPOSITE[e.side])] if e.free else []):
        half, c, cuts = reach(p, s, grid), centre(p.box)[AXIS[s]], dividers(p, AXIS[s])
        ks = range(math.ceil((c - half) / h - 1e-6), math.floor((c + half) / h + 1e-6) + 1)
        out += [(s, side_point(p, s, t - c)) for t in sorted({mid(p, s, grid)} | {k * h for k in ks})
                if all(abs(t - d) >= grid / 4 for d in cuts)]
    return out


def room(e, side, pt, ends, grid):
    """pt keeps a grid unit to the other ports on the side and, on the same side, their order."""
    ax = AXIS[side]
    lo, hi = sorted((e.pt[ax], pt[ax]))
    return all(abs(q.pt[ax] - pt[ax]) > grid - 0.01 and not (side == e.side and lo < q.pt[ax] < hi)
               for q in ends if q is not e and q.el is e.el and q.side == side and q.pt)


def straighten(layout, routes, extra, keep):
    """A line with corners tries other ports for one end, then the other, then the first again: the
    middle of a side or across from a point of the line (see spots). It takes them if it gets fewer
    corners at no higher cost and the ports keep their spacing (see room); among those it prefers
    ports near the middle of a side (see mid). Once all corners are settled, a line with corners moves
    its ports nearer the middle if that adds no corner, no crossing and no more cost than it gains,
    and leaves its label room. Then a straight line that is alone on both its sides moves
    towards the middle of both outlines, as far as the other lines allow."""
    g = layout.theme.grid
    routes = [r for r in routes if not r.vias]
    if not routes:
        return
    cands = {id(e): spots(e, g) for r in routes for e in (r.a, r.b)}
    lat = Lattice(layout, extra + [stub(p, s, g)[0] for c in cands.values() for s, p in c], keep)
    ends = [e for r in layout.connections for e in (r.a, r.b) if e.auto]

    def stubs(cfg):
        (s0, d0), (s1, d1) = (stub(p, s, g) for s, p in cfg)
        return s0, d0, s1, (-d1[0], -d1[1])

    def line(cfg, taken, limit=math.inf):
        s0, d0, s1, d1 = stubs(cfg)
        if lat.blocked[lat.idx(s0)] or lat.blocked[lat.idx(s1)]:
            return None
        found = search(lat, taken, s0, d0, s1, d1, g, limit)
        return found and (simplify([cfg[0][1]] + found[0] + [cfg[1][1]]), found[1])

    middle = {(id(e.el), s): mid(e.el, s, g) for e in ends for s in SIDES}

    def off(r, cfg):  # weighted distance of the ports from the middle of their sides
        return 1.25 * sum(abs(p[AXIS[s]] - middle[id(e.el), s]) for e, (s, p) in zip((r.a, r.b), cfg))

    def least(cfg):  # (points, cost) at least: the line without obstacles
        s0, d0, s1, d1 = stubs(cfg)
        n = bends(s0, d0, s1, d1)
        return n + 2, abs(s0[0] - s1[0]) + abs(s0[1] - s1[1]) + g * n

    def others(r):
        return lat.lines(q for q in layout.connections if q is not r and q.pts)

    def clear(e, t, side):  # off the band of a label inside the outline that juts out over the side
        p, ax = e.el, AXIS[side]
        if not getattr(p.kind, "label_inside", False) or p.sym.texts or not p.el.label:
            return True
        w, h = label_size(p.el.label, layout.theme, True)
        (x0, y0, x1, y1), (out, band) = p.box, (w, h) if ax else (h, w)
        return out <= (x1 - x0 if ax else y1 - y0) or abs(t - centre(p.box)[ax]) >= band / 2 + g / 2

    def roomy(r, pts):  # the label fits beside a segment with a grid unit to spare at both ends
        if not r.conn.label:
            return True
        w, h = label_size(r.conn.label, layout.theme, False)
        return any(abs(a[0] - b[0]) >= w + 2 * g if horizontal(a, b) else abs(a[1] - b[1]) >= h + 2 * g
                   for a, b in zip(pts, pts[1:]))

    def crosses(r, pts):
        return sum(bool(crossing(a, b, c, d)) for a, b in zip(pts, pts[1:])
                   for q in layout.connections if q is not r and q.pts for c, d in zip(q.pts, q.pts[1:]))

    def improve(r, cfg, old, taken, centring):
        """Other ports for one end, then the other, then the first again: fewer corners at no higher
        cost, or with centring as many corners, nearer the middle, at as much more cost as they are
        nearer, with no more crossings and room for the label if it had room."""
        best = (len(old[0]), old[1] + off(r, cfg)), cfg, old
        for k in (0, 1, 0):
            e, pts = (r.a, r.b)[k], best[2][0]
            sides = dict.fromkeys(s for s, _ in cands[id(e)])
            near = [min((c for c in cands[id(e)] if c[0] == s), key=lambda c: abs(c[1][AXIS[s]] - t))
                    for s in sides for t in [middle[id(e.el), s]] + [q[AXIS[s]] for q in pts]]
            for c in dict.fromkeys(near):
                if c == best[1][k] or not room(e, *c, ends, g):
                    continue
                new = best[1][:k] + [c] + best[1][k + 1:]
                (n, lo), w = least(new), off(r, new)
                gain = off(r, cfg) - w if centring else 0
                if centring and (gain < 0.01 or not clear(e, c[1][AXIS[c[0]]], c[0])):
                    continue
                limit = old[1] + 0.01 + gain
                if n >= best[0][0]:
                    limit = min(limit, best[0][1] - w)
                if n > best[0][0] or lo > limit:
                    continue
                found = line(new, taken, limit)
                if found and (len(found[0]), found[1] + w) < best[0] and (
                        not centring or crosses(r, found[0]) <= crosses(r, old[0])
                        and (roomy(r, found[0]) or not roomy(r, old[0]))):
                    best = (len(found[0]), found[1] + w), new, found
        return best

    for centring in (False, True):  # centring once the corners are settled
        for r in [r for r in routes if len(r.pts) > 2]:
            cfg = [(r.a.side, r.a.pt), (r.b.side, r.b.pt)]
            if centring and off(r, cfg) < 0.01:
                continue
            taken = others(r)
            old = line(cfg, taken)
            if not old:
                continue
            best = improve(r, cfg, old, taken, centring)
            if len(best[2][0]) < len(r.pts) or centring and best[1] != cfg and len(best[2][0]) <= len(r.pts):
                (r.a.side, r.a.pt), (r.b.side, r.b.pt) = best[1]
                r.pts = best[2][0]

    def alone(r):  # no other line on the sides of its ends
        return not any(q.el is e.el and q.side == e.side for e in (r.a, r.b) for q in ends if q not in (r.a, r.b))

    for r in [r for r in routes if len(r.pts) == 2 and alone(r)]:
        ax, now = AXIS[r.a.side], [(r.a.side, r.a.pt), (r.b.side, r.b.pt)]
        pa, pb = ({round(p[ax], 2): (s, p) for s, p in cands[id(e)] if s == e.side} for e in (r.a, r.b))
        better = sorted((cfg for t in pa.keys() & pb.keys() if clear(r.a, t, r.a.side) and clear(r.b, t, r.b.side)
                         for cfg in [[pa[t], pb[t]]] if off(r, cfg) < off(r, now) - 0.01),
                        key=lambda cfg: (off(r, cfg), abs(cfg[0][1][ax] - r.a.pt[ax])))
        taken = better and others(r)
        old = better and line(now, taken)
        for cfg in better if old else ():
            found = line(cfg, taken, old[1] + 0.01)
            if found and len(found[0]) == 2:
                (r.a.side, r.a.pt), (r.b.side, r.b.pt) = cfg
                r.pts = found[0]
                break


def route_all(layout):
    free = [r for r in layout.connections if r.a.auto and r.b.auto]
    route_ports(layout, [r for r in layout.connections if r not in free])
    if free:
        route_free(layout, free)
