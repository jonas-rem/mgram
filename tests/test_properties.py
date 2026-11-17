"""Property tests: random diagrams of the types with a placer; each failure prints the seed and the source.

Tests run on all cores (`-n auto` in pyproject.toml; `-n 0` runs one process).
Repeat a case: `uv run pytest tests/test_properties.py --fuzz 18 -k dfd-17`;
a long run: `uv run pytest tests/test_properties.py --fuzz 1000`."""
import hashlib
import math
import os
import random
import re
import signal
import subprocess
import sys
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import pytest

import multigram
from multigram.check import CHECKS
from multigram.labels import SIDES as LABEL_SIDES
from multigram.place import downward
from multigram.scene import Shape

TYPES = [n for n, t in multigram.diagram_types().items() if t.placer]
WORDS = ["data", "config", "readings", "MQTT/TLS", "firmware image", "log", "x", "status report", "user input",
         "a rather long label text", "ack", "[ok]", "retry / reset counter"]
BUDGET = 20  # seconds per render
SEEDS = 6  # per type; --fuzz N for a long run


def text(rng, lines):
    return " | ".join(" ".join(rng.sample(WORDS, rng.randint(1, 2))) for _ in range(lines))


def label(rng):
    n = rng.choice([0, 0, 1, 1, 1, 2])
    return f" : {text(rng, n)}" if n else ""


def hints(rng, p=0.15):
    out = []
    if rng.random() < p:
        out.append(f"col={rng.randint(0, 4)}")
    if rng.random() < p:
        out.append(f"row={rng.choice([0, 1, 2, 3, 1.5])}")
    return out


def element_opts(rng, kind, dtype, hint):
    out = []
    for o in kind.all_options(dtype):
        if o in ("col", "row", "detail", "ref", "highlight") or rng.random() > 0.15:
            continue
        if o in ("w", "h"):
            out.append(f"{o}={rng.choice([1, 2, 3, 4.5, 6, 8])}")
        elif o == "label":
            out.append(f"label={rng.choice(LABEL_SIDES)}")
        else:
            out.append(o)
    return out + hints(rng, hint)


def generate(name, seed, flat=False, hint=0.15):
    """Source text of a random diagram of type `name`; flat: without groups; hint: share of col and row hints."""
    rng, dtype = random.Random(seed), multigram.get_type(name)
    kinds, gkinds = list(dtype.elements.values()), list(dtype.groups)
    groups = {}  # id -> (kind, parent)
    for i in range(rng.choice([0, 0, 1, 2, 3]) if gkinds and not flat else 0):
        parents = [None] + [g for g, (_, p) in groups.items() if p is None or groups[p][1] is None]
        groups[f"g{i}"] = (rng.choice(gkinds), rng.choice(parents))
    els = {f"e{i}": rng.choice([None] + list(groups)) for i in range(2 + int(10.99 * rng.random() ** 2))}
    for g in groups:
        if not any(p == g for p in els.values()) and not any(p == g for _, p in groups.values()):
            els[f"e{len(els)}"] = g
    rows = [" ".join([name] + [f for f in dtype.flags if rng.random() < 0.3])]
    if rng.random() < 0.3:
        rows.append(f"size {rng.choice(multigram.SIZES)}")

    def block(parent, depth):
        units = [("g", g) for g, (_, p) in groups.items() if p == parent] + [("e", e) for e, p in els.items()
                                                                            if p == parent]
        rng.shuffle(units)
        pad = "  " * depth
        for t, u in units:
            if t == "e":
                k = rng.choice(kinds)
                rows.append(" ".join([f"{pad}{k.name}", u] + element_opts(rng, k, dtype, hint)) + label(rng))
            else:
                rows.append(" ".join([f"{pad}{groups[u][0]}", u] + hints(rng, 0.1)) + label(rng) + " {")
                block(u, depth + 1)
                rows.append(pad + "}")

    block(None, 0)
    conns, ids = [], list(els)
    for _ in range(rng.randint(0, len(ids) + 2)):
        ck = rng.choice(list(dtype.connections.values()))
        ends = ids + (list(groups) if ck.to_groups else [])
        a, b = rng.choice(ends), rng.choice(ends)
        r = rng.random()
        if conns and r < 0.15:
            ck, a, b = conns[-1][0], conns[-1][2], conns[-1][1]
        elif conns and r < 0.25:
            ck, a, b = conns[-1][:3]
        elif r < 0.33:
            b = a
        side = [f".{rng.choice('nesw')}" if rng.random() < 0.12 else "" for _ in "ab"]
        opts = [f"{o}={rng.choice(['1', '0..*', 'n'])}" for o in ck.all_options(dtype)
                if o not in ("ref", "highlight") and rng.random() < 0.2]
        conns.append((ck, a, b))
        rows.append(" ".join([ck.name, f"{a}{side[0]}", "->", f"{b}{side[1]}"] + opts) + label(rng))
    return "\n".join(rows) + "\n"


@contextmanager
def budget(seconds=BUDGET):
    def stop(*_):
        raise TimeoutError(f"no result within {seconds} s")
    if not hasattr(signal, "SIGALRM"):
        yield
        return
    old = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


@lru_cache(maxsize=None)
def render(src):
    with budget():
        return multigram.render(src)


# ---------------------------------------------------------------- independent geometry

def flat(a, b):
    return abs(a[1] - b[1]) < 0.5


def step(a, b):
    return tuple((q > p + 0.5) - (q < p - 0.5) for p, q in zip(a, b))


def inside(pt, s, m):
    """pt lies more than m px inside the outline of shape s."""
    x0, y0, x1, y1 = s.box
    if s.round:
        a, b = (x1 - x0) / 2 - m, (y1 - y0) / 2 - m
        return a > 0 and b > 0 and ((pt[0] - (x0 + x1) / 2) / a) ** 2 + ((pt[1] - (y0 + y1) / 2) / b) ** 2 < 1
    return x0 + m < pt[0] < x1 - m and y0 + m < pt[1] < y1 - m


def enters(a, b, s, m=3):
    """Axis-parallel segment a-b runs more than m px inside shape s."""
    x0, y0, x1, y1 = s.box
    i = 0 if flat(a, b) else 1
    lo, hi = sorted((a[i], b[i]))
    c = a[1 - i]
    if s.round:
        ra, rb = ((x1 - x0) / 2 - m, (y1 - y0) / 2 - m)[::1 if i == 0 else -1]
        mid, cc = ((x0 + x1) / 2, (y0 + y1) / 2)[::1 if i == 0 else -1]
        if ra <= 0 or rb <= 0 or abs(c - cc) >= rb:
            return False
        half = ra * math.sqrt(1 - ((c - cc) / rb) ** 2)
        return lo < mid + half and hi > mid - half
    box = (x0 + m, y0 + m, x1 - m, y1 - m)
    return box[1 - i] < c < box[3 - i] and lo < box[2 + i] and hi > box[i]


def cut(a, b, m=2):
    """Boxes a and b overlap by more than m px on both axes."""
    return min(a[2], b[2]) - max(a[0], b[0]) > m and min(a[3], b[3]) - max(a[1], b[1]) > m


def on_outline(pt, box, round_):
    x0, y0, x1, y1 = box
    if round_:
        a, b = (x1 - x0) / 2, (y1 - y0) / 2
        r = math.hypot((pt[0] - (x0 + x1) / 2) / a, (pt[1] - (y0 + y1) / 2) / b)
        return abs(r - 1) * min(a, b) < 0.5
    return ((abs(pt[0] - x0) < 0.5 or abs(pt[0] - x1) < 0.5) and y0 - 0.5 <= pt[1] <= y1 + 0.5
            or (abs(pt[1] - y0) < 0.5 or abs(pt[1] - y1) < 0.5) and x0 - 0.5 <= pt[0] <= x1 + 0.5)


def collinear_shared(a, b, c, d):
    """Length that two collinear axis-parallel segments share; 0 if they are not collinear."""
    i = 0 if flat(a, b) else 1
    if flat(c, d) != (i == 0) or abs(a[1 - i] - c[1 - i]) > 0.5:
        return 0
    return min(max(a[i], b[i]), max(c[i], d[i])) - max(min(a[i], b[i]), min(c[i], d[i]))


# ---------------------------------------------------------------- invariants

def reported(d, check, *parts):
    return any(f.check == check and all(p in f.message for p in parts) for f in d.findings)


def wire_shape(d):
    shapes, frames = {s.id: s for s in d.scene.elements}, {f.id: f for f in d.scene.frames}
    for w in d.scene.lines:
        assert len(w.pts) >= 2, f"{w.name}: {w.pts}"
        segs = w.segments()
        for a, b in segs:
            assert flat(a, b) != (abs(a[0] - b[0]) < 0.5), f"{w.name}: segment {a} -> {b} is oblique or empty"
        for (a, b), (_, c) in zip(segs, segs[1:]):
            assert step(a, b) != step(c, b), f"{w.name}: turns back at {b}"
        for end, pt in zip(w.ends, (w.pts[0], w.pts[-1])):
            if end in shapes:
                assert on_outline(pt, shapes[end].box, shapes[end].round), f"{w.name}: end {pt} is off {end}"
            else:
                assert on_outline(pt, frames[end].box, False), f"{w.name}: end {pt} is off the frame of {end}"


def no_silent_defects(d):
    sc = d.scene
    shapes = [s for s in sc.elements if not s.point]
    for i, a in enumerate(shapes):
        for b in shapes[i + 1:]:
            if cut(a.box, b.box):
                assert reported(d, "overlap", f" {a.id} (", f" {b.id} ("), f"{a.id} and {b.id} overlap"
    for w in sc.lines:
        for a, b in w.segments():
            for s in shapes:
                if enters(a, b, s):
                    assert reported(d, "through", w.name, f" {s.id} near"), f"{w.name} runs through {s.id}"
    for i, w in enumerate(sc.lines):
        for v in sc.lines[i + 1:]:
            if any(collinear_shared(a, b, c, e) > 2 for a, b in w.segments() for c, e in v.segments()):
                assert reported(d, "on-top", w.name, v.name), f"{w.name} and {v.name} run on top of each other"
    for i, l in enumerate(sc.labels):
        assert l.lines, f"label of {l.owner} without text"
        name = f"label '{l.lines[0]}'"
        for m in sc.labels[i + 1:]:
            if cut(l.box, m.box):
                assert reported(d, "label-overlap", name, f"'{m.lines[0]}'"), f"{name} overlaps '{m.lines[0]}'"
        for s in shapes:
            if s.id != l.inside and cut(l.box, s.box) and (not s.round or any(
                    inside(p, s, 2) for p in corners_and_centre(l.box, s.box))):
                assert reported(d, "label-overlap", name, f"overlaps {s.id}"), f"{name} overlaps {s.id}"
        for w in sc.lines:
            if not (l.on_line and l.owner == w.name) and any(
                    enters(a, b, Shape("", "", l.box, 0), 2) for a, b in w.segments()):
                assert reported(d, "label-overlap", name, f"crossed by {w.name}"), f"{name} is crossed by {w.name}"


def corners_and_centre(box, outline):
    """Points of box nearest to the centre of outline, to test a rectangle against an ellipse."""
    cx, cy = (outline[0] + outline[2]) / 2, (outline[1] + outline[3]) / 2
    return [(min(max(cx, box[0]), box[2]), min(max(cy, box[1]), box[3]))]


def frames_nest(d):
    sc = d.scene
    frames = {f.id: f for f in sc.frames}
    within = {f.id: set(f.members) for f in sc.frames}
    for f in sc.frames:
        stack = list(within[f.id])
        while stack:
            new = within.get(stack.pop(), set()) - within[f.id]
            within[f.id] |= new
            stack += new
    boxes = {**{s.id: s.box for s in sc.elements}, **{f.id: f.box for f in sc.frames}}
    for f in sc.frames:
        for m in within[f.id]:
            b, o = boxes[m], f.box
            assert o[0] <= b[0] + 0.01 and o[1] <= b[1] + 0.01 and b[2] <= o[2] + 0.01 and b[3] <= o[3] + 0.01, \
                f"{m} lies outside the frame of its group {f.id}"
        for s in sc.elements:
            if s.id not in within[f.id] and cut(s.box, f.box):
                assert reported(d, "frame", f" {s.id} lies inside the frame of {f.kind} {f.id}"), \
                    f"{s.id} lies in the frame of {f.id}"
        for o in sc.frames:
            if o is not f and o.id not in within[f.id] and f.id not in within[o.id] and cut(f.box, o.box):
                assert reported(d, "frame", f" {o.id}", f" {f.id}"), f"frames {f.id} and {o.id} overlap"


def hints_order(d):
    """In a flat diagram, col hints order the elements along the flow, row hints within a column across it."""
    m = d.model
    if m.groups:
        return
    i = 1 if downward(m, multigram.get_type(m.type)) else 0
    mid = {s.id: ((s.box[i] + s.box[i + 2]) / 2, (s.box[1 - i] + s.box[3 - i]) / 2) for s in d.scene.elements}
    hinted = [(int(e.opts["col"]), e.id) for e in m.elements.values() if "col" in e.opts]
    for ca, a in hinted:
        for cb, b in hinted:
            if ca < cb:
                assert mid[a][0] < mid[b][0], f"{a} (col={ca}) is not before {b} (col={cb})"
            elif ca == cb:
                assert abs(mid[a][0] - mid[b][0]) < 0.5, f"{a} and {b} (col={ca}) are not in one column"
                ra, rb = m.elements[a].opts.get("row"), m.elements[b].opts.get("row")
                if ra is not None and rb is not None and float(ra) < float(rb):
                    assert mid[a][1] < mid[b][1], f"{a} (row={ra}) is not before {b} (row={rb}) in column {ca}"


# ---------------------------------------------------------------- tests

def pytest_generate_tests(metafunc):
    n = metafunc.config.getoption("fuzz") or SEEDS
    if "case" in metafunc.fixturenames:
        metafunc.parametrize("case", [(t, s) for t in TYPES for s in range(n)], ids=lambda c: f"{c[0]}-{c[1]}")
    if "dfd_seed" in metafunc.fixturenames:
        metafunc.parametrize("dfd_seed", range(n), ids=lambda s: f"dfd-{s}")


@contextmanager
def about(src, name, seed):
    try:
        yield
    except Exception as e:
        raise AssertionError(f"{type(e).__name__}: {e}\n\n{name} seed {seed}, repeat with: pytest "
                             f"tests/test_properties.py --fuzz {seed + 1} -k {name}-{seed}\nsource:\n{src}") from e


def shifted(findings, k):
    """Findings as (check, line, message) with the line numbers after line 1 moved back by k."""
    back = lambda n: n - k if n > 1 else n  # noqa: E731
    return [(f.check, back(f.line), re.sub(r"\bline (\d+)", lambda m: f"line {back(int(m[1]))}", f.message))
            for f in findings]


def test_render_is_sound(case):
    src = generate(*case)
    with about(src, *case):
        d = render(src)
        wire_shape(d)
        no_silent_defects(d)
        frames_nest(d)


def test_freeze_keeps_the_render(case):
    src = generate(*case)
    with about(src, *case):
        frozen = multigram.freeze(src)
        assert render(frozen).svg == render(src).svg, f"render changes after freeze:\n{frozen}"
        assert multigram.freeze(frozen) == frozen, "freeze is not idempotent"


def test_comment_changes_only_line_numbers(case):
    src = generate(*case)
    head, rest = src.split("\n", 1)
    with about(src, *case):
        d, e = render(src), multigram.render(f"{head}\n# comment\n\n{rest}")
        assert e.svg == d.svg, "the SVG changes after a comment line (or render is not deterministic)"
        assert shifted(e.findings, 2) == shifted(d.findings, 0)


def test_flat_col_and_row_hints_order_the_elements(case):
    src = generate(*case, flat=True, hint=0.6)
    with about(src, *case):
        hints_order(render(src))


def test_separate_keeps_the_semantic_findings(dfd_seed):
    src = generate("dfd", dfd_seed)
    head, rest = src.split("\n", 1)
    words = head.split()
    other = " ".join([w for w in words if w != "separate"] + ([] if "separate" in words else ["separate"]))
    sem = {c.name for c in multigram.get_type("dfd").checks}

    def semantic(d):  # the first flow of a shared line is named a <-> b
        return sorted((f.check, f.line, f.message.replace(" <-> ", " -> ")) for f in d.findings if f.check in sem)
    with about(src, "dfd", dfd_seed):
        assert semantic(render(src)) == semantic(render(f"{other}\n{rest}"))


def test_render_does_not_depend_on_the_hash_seed():
    cases = [(t, s) for t in TYPES for s in range(2)]
    code = ("import hashlib, sys; sys.path.insert(0, sys.argv[1]); import multigram, test_properties as t\n"
            f"for c in {cases!r}: print(hashlib.sha1(multigram.render(t.generate(*c)).svg.encode()).hexdigest())")
    out = subprocess.run([sys.executable, "-c", code, str(Path(__file__).parent)], capture_output=True, text=True,
                         check=True, env={**os.environ, "PYTHONHASHSEED": "4711"}).stdout.split()
    assert out == [hashlib.sha1(render(generate(*c)).svg.encode()).hexdigest() for c in cases]


QUALITY = {"findings": 39, "corners": 90}  # geometric findings and line corners over SEEDS per type


def test_quality_does_not_get_worse():
    ds = [render(generate(t, s)) for t in TYPES for s in range(SEEDS)]
    now = {"findings": sum(f.check in CHECKS for d in ds for f in d.findings),
           "corners": sum(len(w.pts) - 2 for d in ds for w in d.scene.lines)}
    assert all(now[k] <= QUALITY[k] for k in QUALITY), \
        f"over {len(ds)} random diagrams: {now}, recorded {QUALITY}; if the change is deliberate, update QUALITY"


FOUND = {  # minimised cases that failed before their fix
    "note-without-label": "class\nnote n\n",
    "loop-on-a-frame": "state\ninitial i\nstate g {\n  state a\n}\ntransition i -> g\ntransition g -> g\n",
    "unlabelled-line-in-a-column": "dfd\nprocess a col=0\nprocess b col=0\nflow a -> b\n",
    "loop-on-a-round-outline": "dfd\nprocess p\nexternal x\nflow p -> p.e\nflow p -> x\n",
    "port-snapped-off-the-outline": "state horizontal\nfinal e5 col=3\nstate g0 {\n  state e8\n  state e9\n}\n"
                                    "attach e8 -> e5\nattach e5 -> e9\n",
    "tie-of-a-group-and-an-element": "class\npackage g0 {\n  interface e0 col=3\n  interface e1 : config log\n}\n"
                                     "class e2 : log\nrealizes e0 -> e2 : firmware image\n"
                                     "composition e1 -> e2 from=1 to=1\nassociation e0 -> e0.n\n",
    "label-of-a-two-way-line": "dfd\nprocess e0\nexternal e1\nflow e0 -> e1 : x\nflow e1.w -> e0\n"
                               "flow e0.n -> e1.w\nflow e0.e -> e1 : x\nflow e0 -> e1.w : x\n",
}


@pytest.mark.parametrize("src", FOUND.values(), ids=FOUND)
def test_found_cases(src):
    d = render(src)
    wire_shape(d)
    no_silent_defects(d)
    frames_nest(d)
    assert multigram.render(src.replace("\n", "\n# comment\n\n", 1)).svg == d.svg


# ---------------------------------------------------------------- known defects

@pytest.mark.xfail(strict=True, reason="lines to a frame are routed before the frame takes its final size")
def test_a_line_to_a_frame_ends_on_it():
    wire_shape(multigram.render("state\ninitial i\nstate g : a long composite state label {\n  initial j : a label\n"
                                "}\ntransition i -> g\n"))


@pytest.mark.xfail(strict=True, reason="a loop on a frame is routed before the frame takes its final size")
def test_a_loop_on_a_frame_keeps_its_shape():
    wire_shape(multigram.render("state horizontal\nstate g2 : a rather long label text {\n  final e4 : user input\n}"
                                "\nstate g0 : [ok] x {\n  state g1 {\n    choice e3\n  }\n}\ntransition g2 -> g2\n"
                                "transition e3 -> e4.e\n"))


@pytest.mark.xfail(strict=True, reason="route_free's fallback leg ignores the direction in which a line must arrive")
def test_a_line_without_free_path_still_arrives_at_its_port():
    d = multigram.render("component\nnote a\ncomponent b\nrequires b -> a.w\nrequires a -> a\n"
                         "requires a -> a : status report | config x\n")
    wire_shape(d)
    no_silent_defects(d)


@pytest.mark.xfail(strict=True, reason="sweep compares a group's statement line with an element's position on a tie")
def test_a_comment_line_keeps_the_layout():
    src = ("state\nstate g1 : firmware image config {\n  note e2\n}\nstate g0 : log {\n  choice e7\n}\nchoice e0 col=3\n"
           "choice e1 col=0 row=0\nstate e9\nstate g2 : config firmware image {\n  choice e5\n  final e6\n  note e3\n"
           "  initial e10\n}\nattach e5 -> e0\ntransition g2 -> g1\ntransition e0 -> e7\ntransition e1 -> e9\n"
           "attach e3 -> e0\nattach e0 -> e9\n")
    assert multigram.render(src).svg == multigram.render(src.replace("\n", "\n# comment\n", 1)).svg
