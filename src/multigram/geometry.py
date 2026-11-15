"""Geometry helpers for axis-parallel segments and boxes (x0, y0, x1, y1)."""
import math


def num(v, digits=1):
    """Shortest decimal text of v with at most `digits` decimals."""
    return f"{v:.{digits}f}".rstrip("0").rstrip(".")


def lbox(x, y, w, h):
    return x, y, x + w, y + h


def edges(box):
    """The four sides of a box as segments."""
    x0, y0, x1, y1 = box
    return [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1))]


def seg_box(a, b):
    return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])


def union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def inset(box, m):
    return box[0] + m, box[1] + m, box[2] - m, box[3] - m


def rect_ov(a, b, m):
    return min(a[2], b[2]) - max(a[0], b[0]) > m and min(a[3], b[3]) - max(a[1], b[1]) > m


def ellipse_ov(r, e, m):
    """Rectangle r overlaps the ellipse inside box e by more than m px."""
    a, b = (e[2] - e[0]) / 2 - m, (e[3] - e[1]) / 2 - m
    if a <= 0 or b <= 0:
        return False
    cx, cy = (e[0] + e[2]) / 2, (e[1] + e[3]) / 2
    dx, dy = max(r[0] - cx, 0, cx - r[2]), max(r[1] - cy, 0, cy - r[3])
    return (dx / a) ** 2 + (dy / b) ** 2 < 1


def gap(a, b):
    """Distance between two boxes; 0 if they touch or overlap."""
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return math.hypot(dx, dy)


def collinear(a, b, c):
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 0.5


def horizontal(a, b):
    return abs(a[1] - b[1]) < 0.5


def vertical(a, b):
    return abs(a[0] - b[0]) < 0.5


def seg_hits(a, b, r):
    """Axis-parallel segment a-b enters the open rectangle r."""
    x0, y0, x1, y1 = r
    if x1 <= x0 or y1 <= y0:
        return False
    sx0, sx1 = sorted((a[0], b[0]))
    sy0, sy1 = sorted((a[1], b[1]))
    return sx0 < x1 and sx1 > x0 and sy0 < y1 and sy1 > y0


def seg_hits_ellipse(a, b, r):
    """Axis-parallel segment a-b enters the open ellipse inside rectangle r."""
    rx, ry = (r[2] - r[0]) / 2, (r[3] - r[1]) / 2
    if rx <= 0 or ry <= 0:
        return False
    cx, cy = r[0] + rx, r[1] + ry
    i = 0 if horizontal(a, b) else 1  # axis along the segment
    c, rc, rd = (cy, ry, rx) if i == 0 else (cx, rx, ry)
    q = (a[1 - i] - c) / rc
    if abs(q) >= 1:
        return False
    half = rd * math.sqrt(1 - q * q)
    mid = cx if i == 0 else cy
    return min(a[i], b[i]) < mid + half and max(a[i], b[i]) > mid - half


def shared(a, b, c, d, axis):
    """Length of the common extent of segments a-b and c-d along axis 0 (x) or 1 (y)."""
    lo = max(min(a[axis], b[axis]), min(c[axis], d[axis]))
    hi = min(max(a[axis], b[axis]), max(c[axis], d[axis]))
    return hi - lo


def overlap(a, b, c, d):
    """Two collinear segments share more than 1 px."""
    if horizontal(a, b) and horizontal(c, d) and abs(a[1] - c[1]) < 1:
        return shared(a, b, c, d, 0) > 1
    if vertical(a, b) and vertical(c, d) and abs(a[0] - c[0]) < 1:
        return shared(a, b, c, d, 1) > 1
    return False


def parallel_gap(a, b, c, d, length=1):
    """Distance of two parallel segments that run side by side for more than `length`, else None."""
    if horizontal(a, b) and horizontal(c, d) and shared(a, b, c, d, 0) > length:
        return abs(a[1] - c[1])
    if vertical(a, b) and vertical(c, d) and shared(a, b, c, d, 1) > length:
        return abs(a[0] - c[0])
    return None


def crossing(a, b, c, d):
    """Point where a horizontal and a vertical segment cross inside both, else None."""
    if vertical(a, b) and horizontal(c, d):
        a, b, c, d = c, d, a, b
    if not (horizontal(a, b) and vertical(c, d)) or vertical(a, b):
        return None
    x, y = c[0], a[1]
    m = 0.5
    if min(a[0], b[0]) + m < x < max(a[0], b[0]) - m and min(c[1], d[1]) + m < y < max(c[1], d[1]) - m:
        return x, y
    return None


def on_seg(p, a, b, inner=False):
    m = 0.5
    if inner and (math.dist(p, a) < m or math.dist(p, b) < m):
        return False
    return (min(a[0], b[0]) - m <= p[0] <= max(a[0], b[0]) + m
            and min(a[1], b[1]) - m <= p[1] <= max(a[1], b[1]) + m and collinear(a, b, p))


def on_box(p, box):
    x0, y0, x1, y1 = box
    x, y, m = p[0], p[1], 0.5
    return (((abs(x - x0) < m or abs(x - x1) < m) and y0 - m <= y <= y1 + m)
            or ((abs(y - y0) < m or abs(y - y1) < m) and x0 - m <= x <= x1 + m))


def trim(pts, start, end):
    """pts with the first segment shortened by `start` px and the last by `end`."""
    def back(p, q, k):  # p moved k px towards q
        d = math.dist(p, q) or 1
        return p[0] + (q[0] - p[0]) * k / d, p[1] + (q[1] - p[1]) * k / d

    pts = list(pts)
    if start:
        pts[0] = back(pts[0], pts[1], start)
    if end:
        pts[-1] = back(pts[-1], pts[-2], end)
    return pts


def end_box(p, q, n):
    """The last n px of segment p-q before q, 5 px to each side: where a head sits."""
    d = math.dist(p, q) or 1
    ux, uy = (q[0] - p[0]) / d, (q[1] - p[1]) / d
    return (min(q[0], q[0] - ux * n) - 5 * abs(uy), min(q[1], q[1] - uy * n) - 5 * abs(ux),
            max(q[0], q[0] - ux * n) + 5 * abs(uy), max(q[1], q[1] - uy * n) + 5 * abs(ux))


def head_boxes(pts, heads):
    """Boxes of the shapes at the start and end of a line; heads: their lengths, 0 for none."""
    if len(pts) < 2:
        return []
    return [end_box(p, q, n) for p, q, n in ((pts[1], pts[0], heads[0]), (pts[-2], pts[-1], heads[1])) if n]
