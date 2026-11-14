"""Geometry helpers for axis-parallel segments and boxes (x0, y0, x1, y1)."""
import math


def lbox(x, y, w, h):
    return x, y, x + w, y + h


def union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def inset(box, m):
    return box[0] + m, box[1] + m, box[2] - m, box[3] - m


def rect_ov(a, b, m):
    return min(a[2], b[2]) - max(a[0], b[0]) > m and min(a[3], b[3]) - max(a[1], b[1]) > m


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


def parallel_gap(a, b, c, d):
    """Distance of two parallel segments that run side by side, else None."""
    if horizontal(a, b) and horizontal(c, d) and shared(a, b, c, d, 0) > 1:
        return abs(a[1] - c[1])
    if vertical(a, b) and vertical(c, d) and shared(a, b, c, d, 1) > 1:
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
