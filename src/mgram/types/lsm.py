# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Linear Statechart Notation (LSM): hierarchical state machines as an outline with rails and vertical lanes."""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import scene as sc
from ..dsl import Group, MgramError
from ..grid import detail_marker
from ..registry import HIGHLIGHT, Check, DiagramType, ElementKind, GroupKind
from ..text import width

ROW_H = 24  # px between row centres (matches Samek's reference renderer)
INDENT = 22  # px per nesting level
LANE_GAP = 14  # px between vertical transition lanes
LABEL_GAP = 14  # px between the widest label and the first vertical lane
RAIL_TAIL = 14  # px of state rail past the last vertical lane
STUB_LEN = 18  # px horizontal stub for internal transitions
BALL_R = 4.2  # px radius of initial-transition circle
HIST_R = 7.0  # px radius of H / H* history circle
DIAMOND_R = 4.5  # px half-diagonal of choice guard diamond
DOT_R = 2.8  # px radius of lane junction dot
SQUARE_R = 3.0  # px half-size of internal-transition end square
ARROW_LEN = 7.5  # px length of vertical arrowhead
ARROW_W = 3.8  # px half-width of vertical arrowhead
FOLD_S = 3.6  # px half-size of fold triangle
MIN_RAIL = 36  # px minimum rail length when there are no vertical lanes


@dataclass
class StateNode:
    id: str
    name: str
    line: int
    parent: str | None
    opts: dict
    is_group: bool
    folded: bool = False
    entry: object | None = None
    exit: object | None = None
    initial: object | None = None
    history: object | None = None
    transitions: list = field(default_factory=list)  # list[TranNode]
    substates: list = field(default_factory=list)  # list[StateNode]


@dataclass
class TranNode:
    """A transition row (on) or choice branch (when / else), optionally holding nested branches."""
    kind: str  # "on", "when", "else"
    line: int
    label: str  # trigger or guard text
    action: str  # optional action text (without leading '/')
    target: str | None
    to_history: bool
    opts: dict
    folded: bool = False
    branches: list = field(default_factory=list)  # list[TranNode]
    source_state: str = ""


@dataclass
class Row:
    kind: str  # "top_init", "state", "entry", "exit", "initial", "history", "on", "when", "else"
    depth: int  # state nesting depth (0 for top_init and top-level states)
    choice_depth: int  # extra indentation inside choice subtrees
    line: int
    label: str = ""
    action: str = ""
    state_id: str | None = None  # for state rows
    source_state: str | None = None  # enclosing state id
    target: str | None = None  # resolved target state id (after folding)
    raw_target: str | None = None  # original target state id
    to_history: bool = False
    deep_history: bool = False  # for history declaration rows
    folded: bool = False
    has_contents: bool = False
    internal: bool = False  # internal transition / branch (no target, not a choice parent)
    is_choice_parent: bool = False
    highlight: bool = False
    opts: dict = field(default_factory=dict)
    parent_row: int | None = None  # index of parent state row or choice parent row
    index: int = 0
    y: float = 0.0
    x: float = 0.0
    label_end: float = 0.0


@dataclass
class Net:
    """One or more transitions sharing a vertical lane to the same target rail."""
    target_row: int
    to_history: bool
    deep_history: bool
    sources: list  # list[Row]
    lane: int = 0

    @property
    def lo(self):
        return min(self.target_row, *(r.index for r in self.sources))

    @property
    def hi(self):
        return max(self.target_row, *(r.index for r in self.sources))


@dataclass
class Layout:
    model: object
    dtype: object
    theme: object
    states: dict = field(default_factory=dict)  # state id -> StateNode
    top_states: list = field(default_factory=list)
    top_initial: object | None = None
    rows: list = field(default_factory=list)
    nets: list = field(default_factory=list)
    issues: dict = field(default_factory=lambda: {
        "initial": [], "unreachable": [], "history": [], "choice": [], "ambiguous": [],
    })
    scene: object = None


# ---------------------------------------------------------------- parsing & tree building

def _split_action(parts):
    """Split 'trigger / action' (or '[guard] / action') into (head, action)."""
    text = " ".join(parts).strip()
    if not text:
        return "", ""
    if "/" in text:
        head, _, act = text.partition("/")
        return head.strip(), act.strip()
    return text, ""


def _parse_tran(u, kids, source_state, issues):
    """Parse an `on`, `when` or `else` element or choice group into a TranNode."""
    is_group = isinstance(u, Group)
    kind = u.kind
    head, action = _split_action(u.label)
    if kind == "else":
        if head and not action:
            action = head
        head = "[else]"
    elif kind == "when":
        if head and not (head.startswith("[") and head.endswith("]")):
            head = f"[{head}]"
        elif not head:
            head = "[?]"
    elif kind == "on" and not head:
        raise MgramError("transition 'on' needs a trigger label, e.g. 'on to=next : EVENT'", u.line)

    target = u.opts.get("to") if not is_group else None
    to_history = bool(u.opts.get("history")) if not is_group else False
    folded = bool(u.opts.get("fold")) if is_group else False
    node = TranNode(kind, u.line, head, action, target, to_history, u.opts, folded=folded, source_state=source_state)

    if is_group:
        raw_children = sorted(kids.get(u.id, []), key=lambda c: c.line)
        seen_else = False
        for ch in raw_children:
            if ch.kind not in ("when", "else"):
                raise MgramError(f"{ch.kind} cannot sit inside a {kind} choice; use 'when' or 'else'", ch.line)
            if ch.kind == "else":
                if seen_else:
                    raise MgramError("a choice can have at most one 'else' branch", ch.line)
                seen_else = True
            elif seen_else:
                issues["choice"].append((ch.line, f"guard branch after 'else' in choice at line {u.line}",
                                         "move 'else' to the end of the choice"))
            node.branches.append(_parse_tran(ch, kids, source_state, issues))
        if len(node.branches) < 2:
            issues["choice"].append((u.line, f"choice '{head}' has {len(node.branches)} branch(es)",
                                     "give it at least two 'when'/'else' branches, or make it a direct transition"))
    return node


def _parse_state(u, kids, parent_id, states, issues):
    is_group = isinstance(u, Group)
    name = " ".join(u.label).strip() or u.id
    folded = bool(u.opts.get("fold"))
    node = StateNode(u.id, name, u.line, parent_id, u.opts, is_group=is_group, folded=folded)
    states[u.id] = node
    if not is_group:
        return node

    for ch in sorted(kids.get(u.id, []), key=lambda c: c.line):
        if ch.kind == "entry":
            if isinstance(ch, Group):
                raise MgramError("entry cannot be a group", ch.line)
            if node.entry is not None:
                raise MgramError(f"state '{u.id}' already has an entry action (line {node.entry.line})", ch.line)
            node.entry = ch
        elif ch.kind == "exit":
            if isinstance(ch, Group):
                raise MgramError("exit cannot be a group", ch.line)
            if node.exit is not None:
                raise MgramError(f"state '{u.id}' already has an exit action (line {node.exit.line})", ch.line)
            node.exit = ch
        elif ch.kind == "initial":
            if isinstance(ch, Group):
                raise MgramError("initial cannot be a group", ch.line)
            if node.initial is not None:
                raise MgramError(f"state '{u.id}' already has an initial transition (line {node.initial.line})", ch.line)
            if not ch.opts.get("to"):
                raise MgramError("initial needs a target: write 'initial to=<state>'", ch.line)
            node.initial = ch
        elif ch.kind == "history":
            if isinstance(ch, Group):
                raise MgramError("history cannot be a group", ch.line)
            if node.history is not None:
                raise MgramError(f"state '{u.id}' already has a history pseudostate (line {node.history.line})", ch.line)
            if not ch.opts.get("to"):
                raise MgramError("history needs a default target: write 'history [deep] to=<state>'", ch.line)
            node.history = ch
        elif ch.kind == "on":
            node.transitions.append(_parse_tran(ch, kids, u.id, issues))
        elif ch.kind == "state":
            node.substates.append(_parse_state(ch, kids, u.id, states, issues))
        else:
            raise MgramError(f"'{ch.kind}' cannot sit directly inside state '{u.id}'", ch.line)
    return node


def _is_descendant(states, candidate_id, ancestor_id):
    cur = states.get(candidate_id)
    while cur is not None:
        if cur.parent == ancestor_id:
            return True
        cur = states.get(cur.parent) if cur.parent else None
    return False


def _iter_tran_leaves(tran):
    if tran.branches:
        for b in tran.branches:
            yield from _iter_tran_leaves(b)
    else:
        yield tran


def _validate_tree(lay):
    """Validate target references and collect semantic check findings."""
    states = lay.states

    def check_target(target, line, what):
        if target not in states:
            raise MgramError(f"{what}: unknown target state '{target}'", line)

    if lay.top_initial is not None:
        check_target(lay.top_initial.opts["to"], lay.top_initial.line, "initial")
    elif lay.top_states:
        lay.issues["initial"].append((lay.top_states[0].line, "the statechart has no top-level initial transition",
                                      f"add 'initial to={lay.top_states[0].id}' before the states"))

    for st in states.values():
        if st.initial is not None:
            tgt = st.initial.opts["to"]
            check_target(tgt, st.initial.line, f"initial in '{st.id}'")
            if not st.substates:
                lay.issues["initial"].append((st.initial.line, f"leaf state '{st.id}' has an initial transition",
                                              "remove it or add substates"))
            elif not _is_descendant(states, tgt, st.id):
                lay.issues["initial"].append((st.initial.line,
                                              f"initial transition of '{st.id}' targets '{tgt}', which is not inside '{st.id}'",
                                              f"target a substate of '{st.id}'"))
        elif st.substates:
            lay.issues["initial"].append((st.line, f"composite state '{st.id}' has no initial transition",
                                          f"add 'initial to={st.substates[0].id}' inside '{st.id}'"))

        if st.history is not None:
            tgt = st.history.opts["to"]
            check_target(tgt, st.history.line, f"history in '{st.id}'")
            if not st.substates:
                lay.issues["history"].append((st.history.line, f"leaf state '{st.id}' has a history pseudostate",
                                              "remove it or add substates"))
            elif not _is_descendant(states, tgt, st.id):
                lay.issues["history"].append((st.history.line,
                                              f"history of '{st.id}' targets '{tgt}', which is not inside '{st.id}'",
                                              f"target a substate of '{st.id}'"))

        seen_trigs = {}
        for tr in st.transitions:
            trig = tr.label
            if trig in seen_trigs:
                lay.issues["ambiguous"].append((tr.line,
                                                f"state '{st.id}' handles '{trig}' twice (first at line {seen_trigs[trig]})",
                                                "merge them into one 'on' choice block with 'when' guards"))
            else:
                seen_trigs[trig] = tr.line
            for leaf in _iter_tran_leaves(tr):
                if leaf.target:
                    check_target(leaf.target, leaf.line, f"transition '{tr.label}'")
                    if leaf.to_history and states[leaf.target].history is None:
                        lay.issues["history"].append((leaf.line,
                                                      f"transition to history of '{leaf.target}', which has no 'history' declaration",
                                                      f"add 'history to=<substate>' inside '{leaf.target}' or remove 'history'"))
                elif leaf.to_history:
                    raise MgramError("'history' flag requires 'to=<state>'", leaf.line)

    # Reachability from top-level initial transition
    if lay.top_initial is not None:
        reached = set()

        def enter(sid):
            if sid in reached or sid not in states:
                return
            reached.add(sid)
            st = states[sid]
            # Entering a substate also activates its ancestors
            if st.parent:
                enter(st.parent)
            if st.initial is not None:
                enter(st.initial.opts["to"])
            if st.history is not None:
                enter(st.history.opts["to"])

        enter(lay.top_initial.opts["to"])
        grew = True
        while grew:
            grew = False
            for sid in list(reached):
                st = states[sid]
                for tr in st.transitions:
                    for leaf in _iter_tran_leaves(tr):
                        if leaf.target and leaf.target not in reached:
                            enter(leaf.target)
                            grew = True
        for st in states.values():
            if st.id not in reached:
                lay.issues["unreachable"].append((st.line, f"state '{st.id}' cannot be reached from the initial transition",
                                                  f"add a transition to '{st.id}' or remove it"))


# ---------------------------------------------------------------- row flattening & lane routing

def _outermost_folded_ancestor(states, sid):
    """If `sid` is hidden inside a folded ancestor, return the outermost folded ancestor's id; else None."""
    ancestors = []
    cur = states[sid].parent
    while cur is not None:
        ancestors.append(cur)
        cur = states[cur].parent
    for aid in reversed(ancestors):
        if states[aid].folded:
            return aid
    return None


def _flatten_rows(lay):
    """Walk the state hierarchy in Samek's fixed depth-first order, skipping folded contents."""
    rows = []

    def add_row(row):
        row.index = len(rows)
        rows.append(row)
        return row.index

    if lay.top_initial is not None:
        _, act = _split_action(lay.top_initial.label)
        if not act and lay.top_initial.label:
            act = " ".join(lay.top_initial.label).strip()
        add_row(Row("top_init", 0, 0, lay.top_initial.line, action=act,
                    raw_target=lay.top_initial.opts["to"],
                    highlight="highlight" in lay.top_initial.opts, opts=lay.top_initial.opts))

    def walk_tran(tr, depth, choice_depth, source_state, parent_row):
        is_choice = bool(tr.branches)
        idx = add_row(Row(
            tr.kind, depth, choice_depth, tr.line,
            label=tr.label, action=tr.action, source_state=source_state,
            raw_target=tr.target, to_history=tr.to_history,
            folded=tr.folded, has_contents=is_choice,
            internal=(not is_choice and tr.target is None),
            is_choice_parent=is_choice,
            highlight="highlight" in tr.opts, opts=tr.opts, parent_row=parent_row,
        ))
        if is_choice and not tr.folded:
            for br in tr.branches:
                walk_tran(br, depth, choice_depth + 1, source_state, idx)

    def walk_state(st, depth, parent_row):
        has_contents = bool(st.entry or st.exit or st.initial or st.history or st.transitions or st.substates or st.folded)
        idx = add_row(Row(
            "state", depth, 0, st.line, label=st.name, state_id=st.id,
            folded=st.folded, has_contents=has_contents,
            highlight="highlight" in st.opts, opts=st.opts, parent_row=parent_row,
        ))
        if st.folded:
            return
        if st.entry is not None:
            act = " ".join(st.entry.label).strip().lstrip("/").strip()
            add_row(Row("entry", depth + 1, 0, st.entry.line, label="entry", action=act,
                        source_state=st.id, highlight="highlight" in st.entry.opts,
                        opts=st.entry.opts, parent_row=idx))
        if st.exit is not None:
            act = " ".join(st.exit.label).strip().lstrip("/").strip()
            add_row(Row("exit", depth + 1, 0, st.exit.line, label="exit", action=act,
                        source_state=st.id, highlight="highlight" in st.exit.opts,
                        opts=st.exit.opts, parent_row=idx))
        if st.initial is not None:
            act = " ".join(st.initial.label).strip().lstrip("/").strip()
            add_row(Row("initial", depth + 1, 0, st.initial.line, action=act,
                        source_state=st.id, raw_target=st.initial.opts["to"],
                        highlight="highlight" in st.initial.opts, opts=st.initial.opts, parent_row=idx))
        if st.history is not None:
            act = " ".join(st.history.label).strip().lstrip("/").strip()
            add_row(Row("history", depth + 1, 0, st.history.line, action=act,
                        source_state=st.id, raw_target=st.history.opts["to"],
                        deep_history=bool(st.history.opts.get("deep")),
                        highlight="highlight" in st.history.opts, opts=st.history.opts, parent_row=idx))
        for tr in st.transitions:
            walk_tran(tr, depth + 1, 0, st.id, idx)
        for sub in st.substates:
            walk_state(sub, depth + 1, idx)

    for st in lay.top_states:
        walk_state(st, 0, None)

    # Resolve targets (redirect transitions targeting hidden substates to the outermost folded ancestor)
    state_row = {r.state_id: r.index for r in rows if r.kind == "state"}
    for r in rows:
        if r.raw_target:
            folded_anc = _outermost_folded_ancestor(lay.states, r.raw_target)
            if folded_anc is not None:
                r.target = folded_anc
                r.to_history = False
            else:
                r.target = r.raw_target
            assert r.target in state_row

    lay.rows = rows
    return state_row


def _assign_lanes(lay, state_row, separate=False):
    """Group transitions into nets by (target_row, to_history) and assign vertical lanes shortest-first."""
    grouped = {}
    nets = []
    for r in lay.rows:
        if not r.target:
            continue
        t_idx = state_row[r.target]
        deep = bool(r.to_history and lay.states[r.target].history and lay.states[r.target].history.opts.get("deep"))
        if separate:
            nets.append(Net(t_idx, r.to_history, deep, [r]))
        else:
            key = (t_idx, r.to_history)
            if key not in grouped:
                grouped[key] = Net(t_idx, r.to_history, deep, [])
                nets.append(grouped[key])
            grouped[key].sources.append(r)

    # Shortest-first order (Section 2.7), tie-breaking by first row for determinism
    order = sorted(nets, key=lambda n: (n.hi - n.lo, n.lo))
    lanes: list[list[tuple[int, int]]] = []  # lane -> list of occupied [lo, hi] inclusive intervals
    for net in order:
        lo, hi = net.lo, net.hi
        placed = False
        for li, intervals in enumerate(lanes):
            if all(hi < a or lo > b for a, b in intervals):
                intervals.append((lo, hi))
                net.lane = li
                placed = True
                break
        if not placed:
            net.lane = len(lanes)
            lanes.append([(lo, hi)])

    lay.nets = nets
    return len(lanes)


# ---------------------------------------------------------------- drawing helpers

def _fold_triangle(cx, cy, folded, cls, line):
    s = FOLD_S
    if folded:
        pts = [(cx - s * 0.7, cy - s), (cx + s, cy), (cx - s * 0.7, cy + s)]
    else:
        pts = [(cx - s, cy - s * 0.65), (cx + s, cy - s * 0.65), (cx, cy + s * 0.85)]
    return sc.Polygon(pts, cls, line)


def _v_arrow(x, y, down, cls, line):
    """Filled vertical arrowhead whose tip touches (x, y)."""
    dy = -ARROW_LEN if down else ARROW_LEN
    return sc.Polygon([(x, y), (x - ARROW_W, y + dy), (x + ARROW_W, y + dy)], cls, line)


def _diamond(cx, cy, r, cls, line):
    return sc.Polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], cls, line)


def _history_badge(cx, cy, deep, cls_circ, cls_txt, line):
    txt = "H*" if deep else "H"
    return [
        sc.Circle(cx, cy, HIST_R, cls_circ, line),
        sc.Text(cx, cy + 3.2, txt, cls_txt, "middle", line),
    ]


# ---------------------------------------------------------------- build

def build(model, dtype, theme, title="diagram"):
    for t in model.texts:
        raise MgramError("lsm has no free 'text at X,Y'", t.line)
    for e in model.elements.values():
        if e.at is not None:
            raise MgramError("lsm has no 'at X,Y'; the outline order is the layout", e.line)

    kids = {}
    for u in [*model.groups.values(), *model.elements.values()]:
        pid = u.parent if isinstance(u, Group) else u.group
        kids.setdefault(pid, []).append(u)

    lay = Layout(model, dtype, theme)
    for u in sorted(kids.get(None, []), key=lambda c: c.line):
        if u.kind == "initial":
            if isinstance(u, Group):
                raise MgramError("initial cannot be a group", u.line)
            if lay.top_initial is not None:
                raise MgramError(f"second top-level initial transition (first at line {lay.top_initial.line})", u.line)
            if not u.opts.get("to"):
                raise MgramError("initial needs a target: write 'initial to=<state>'", u.line)
            lay.top_initial = u
        elif u.kind == "state":
            lay.top_states.append(_parse_state(u, kids, None, lay.states, lay.issues))
        else:
            raise MgramError(f"'{u.kind}' must be inside a state block", u.line)

    _validate_tree(lay)
    state_row = _flatten_rows(lay)
    separate = "separate" in model.flags
    n_lanes = _assign_lanes(lay, state_row, separate=separate)

    pad = theme.pad
    fs = theme.font_size
    top_guide_x = pad + 4
    base_x = top_guide_x + 16  # fold marker x of depth-0 states

    # 1. Compute row positions and measure labels
    max_label_end = base_x + 60
    for i, r in enumerate(lay.rows):
        r.y = pad + ROW_H / 2 + i * ROW_H
        r.x = base_x + r.depth * INDENT + r.choice_depth * (INDENT - 4)

        if r.kind == "state":
            text_x = r.x + 10
            disp = f"{r.label} ..." if r.folded else r.label
            end = text_x + width(disp, fs, bold=True)
            if r.opts.get("detail"):
                end += 12
        elif r.kind in ("entry", "exit"):
            text_x = r.x + 4
            end = text_x + width(r.label, fs, bold=True)
            if r.action:
                end += 4 + width(f"/ {r.action}", fs)
        elif r.kind == "top_init":
            text_x = r.x
            end = text_x + BALL_R + 4
            if r.action:
                end += width(f"/ {r.action}", fs)
        elif r.kind == "initial":
            text_x = r.x + 8
            end = text_x + BALL_R + 4
            if r.action:
                end += width(f"/ {r.action}", fs)
        elif r.kind == "history":
            text_x = r.x + 8
            end = text_x + HIST_R + 4
            if r.action:
                end += width(f"/ {r.action}", fs)
        elif r.kind == "on":
            text_x = r.x + (10 if r.is_choice_parent else 4)
            disp = f"{r.label} ..." if r.folded else r.label
            end = text_x + width(disp, fs, bold=True)
            if r.action and not r.folded:
                end += 4 + width(f"/ {r.action}", fs)
            if r.internal:
                end += 8 + STUB_LEN + SQUARE_R
        else:  # when / else
            text_x = r.x + 10
            disp = f"{r.label} ..." if r.folded else r.label
            end = text_x + width(disp, fs, bold=True)
            if r.action and not r.folded:
                end += 4 + width(f"/ {r.action}", fs)
            if r.internal:
                end += 8 + STUB_LEN + SQUARE_R

        r.label_end = end
        if end > max_label_end:
            max_label_end = end

    lane_x0 = max_label_end + LABEL_GAP
    if n_lanes > 0:
        rail_end = lane_x0 + (n_lanes - 1) * LANE_GAP + RAIL_TAIL
    else:
        rail_end = max_label_end + MIN_RAIL

    scene = sc.Scene(title=title, size=model.size, size_line=model.size_line)

    # Highlight state/transition tracking (focus-style emphasis)
    hl_states = {r.state_id for r in lay.rows if r.kind == "state" and r.highlight}
    # Highlighting a state also highlights its own direct transitions
    hl_rows = {r.index for r in lay.rows if r.highlight or (r.source_state in hl_states and r.kind not in ("state", "entry", "exit"))}

    # Layer 1: highlight row bands
    for r in lay.rows:
        if r.highlight:
            scene.add(sc.Rect(pad - 4, r.y - ROW_H / 2 + 1, rail_end + 4, r.y + ROW_H / 2 - 1, "hl-fill", rx=3,
                              line=r.line))

    # Layer 2: nesting guides (red vertical lines connecting sibling states under their superstate)
    def draw_guide(gx, y_top, child_rows, line):
        if not child_rows:
            return
        y_bot = child_rows[-1].y
        scene.add(sc.Polyline([(gx, y_top), (gx, y_bot)], "lsm-guide", line))
        for cr in child_rows:
            tick_end = cr.x - (FOLD_S + 3 if cr.has_contents else 1)
            scene.add(sc.Polyline([(gx, cr.y), (tick_end, cr.y)], "lsm-guide", cr.line))

    top_state_rows = [r for r in lay.rows if r.kind == "state" and r.depth == 0]
    if top_state_rows:
        y_start = lay.rows[0].y - ROW_H / 2 + 2
        draw_guide(top_guide_x, y_start, top_state_rows, top_state_rows[0].line)

    for r in lay.rows:
        if r.kind == "state" and not r.folded:
            direct_subs = [c for c in lay.rows if c.kind == "state" and c.parent_row == r.index]
            if direct_subs:
                draw_guide(r.x, r.y + FOLD_S + 3, direct_subs, r.line)

    # Layer 3: state rails
    for r in lay.rows:
        if r.kind != "state":
            continue
        rail_start = r.label_end + 8
        cls = "lsm-rail-hl" if r.highlight else "lsm-rail"
        if rail_start < rail_end:
            scene.add(sc.Polyline([(rail_start, r.y), (rail_end, r.y)], cls, r.line))

    # Layer 4: choice spines (blue vertical lines connecting choice branches under their parent)
    for r in lay.rows:
        if r.is_choice_parent and not r.folded:
            direct_br = [c for c in lay.rows if c.parent_row == r.index and c.kind in ("when", "else")]
            if direct_br:
                sx = r.x
                scene.add(sc.Polyline([(sx, r.y + FOLD_S + 3), (sx, direct_br[-1].y)], "lsm-spine", r.line))
                for br in direct_br:
                    scene.add(sc.Polyline([(sx, br.y), (br.x - DIAMOND_R - 1, br.y)], "lsm-spine", br.line))

    # Layer 5: horizontal wires from transition rows to their vertical lanes, and internal stubs
    net_by_src = {src.index: net for net in lay.nets for src in net.sources}
    for r in lay.rows:
        is_hl = r.index in hl_rows
        if r.index in net_by_src:
            net = net_by_src[r.index]
            lx = lane_x0 + net.lane * LANE_GAP
            wx0 = r.label_end + 6
            cls = "lsm-tran-hl" if is_hl else "lsm-tran"
            scene.add(sc.Polyline([(wx0, r.y), (lx, r.y)], cls, r.line))
        elif r.internal:
            sx0 = r.label_end - (STUB_LEN + SQUARE_R)
            sx1 = sx0 + STUB_LEN
            cls = "lsm-tran-hl" if is_hl else "lsm-tran"
            sq_cls = "lsm-fill-hl" if is_hl else "lsm-fill"
            scene.add(sc.Polyline([(sx0, r.y), (sx1, r.y)], cls, r.line))
            scene.add(sc.Rect(sx1 - SQUARE_R, r.y - SQUARE_R, sx1 + SQUARE_R, r.y + SQUARE_R, sq_cls, line=r.line))

    # Layer 6: vertical lanes with white/bg halos at crossings, plus arrowheads, junctions & history markers
    for net in lay.nets:
        lx = lane_x0 + net.lane * LANE_GAP
        y_lo = lay.rows[net.lo].y
        y_hi = lay.rows[net.hi].y
        y_tgt = lay.rows[net.target_row].y
        has_above = any(s.index < net.target_row for s in net.sources)
        has_below = any(s.index > net.target_row for s in net.sources)
        net_line = net.sources[0].line
        net_hl = any(s.index in hl_rows for s in net.sources)

        # Halo interrupts crossed rails & horizontal wires cleanly without clipping start/end corners
        if y_hi - y_lo > ROW_H:
            h_pad = 10
            if has_above and has_below:
                if y_tgt - h_pad > y_lo + h_pad:
                    scene.add(sc.Polyline([(lx, y_lo + h_pad), (lx, y_tgt - h_pad)], "lsm-halo", net_line))
                if y_hi - h_pad > y_tgt + h_pad:
                    scene.add(sc.Polyline([(lx, y_tgt + h_pad), (lx, y_hi - h_pad)], "lsm-halo", net_line))
            elif has_above:
                if y_tgt - h_pad > y_lo + h_pad:
                    scene.add(sc.Polyline([(lx, y_lo + h_pad), (lx, y_tgt - h_pad)], "lsm-halo", net_line))
            elif has_below:
                if y_hi - h_pad > y_tgt + h_pad:
                    scene.add(sc.Polyline([(lx, y_tgt + h_pad), (lx, y_hi - h_pad)], "lsm-halo", net_line))

        # Main vertical lane line
        all_hl = all(s.index in hl_rows for s in net.sources)
        lane_cls = "lsm-tran-hl" if all_hl else "lsm-tran"
        # Trim line slightly at target end if ending in an arrowhead or history badge
        y_top_end = y_lo
        y_bot_end = y_hi
        if not net.to_history:
            if not has_above and has_below:
                y_top_end = y_tgt + ARROW_LEN * 0.7
            if has_above and not has_below:
                y_bot_end = y_tgt - ARROW_LEN * 0.7
        scene.add(sc.Polyline([(lx, y_top_end), (lx, y_bot_end)], lane_cls, net_line))

        # Highlighted sub-segments when only some sources in a shared net are highlighted
        if net_hl and not all_hl:
            for s in net.sources:
                if s.index in hl_rows:
                    y_end = y_tgt if net.to_history else (y_tgt - ARROW_LEN * 0.7 if s.y < y_tgt else y_tgt + ARROW_LEN * 0.7)
                    scene.add(sc.Polyline([(lx, s.y), (lx, y_end)], "lsm-tran-hl", s.line))

        # Junction dots where a source joins the lane strictly between y_lo and y_hi
        for s in net.sources:
            if net.lo < s.index < net.hi:
                dot_cls = "lsm-fill-hl" if s.index in hl_rows else "lsm-fill"
                scene.add(sc.Circle(lx, s.y, DOT_R, dot_cls, s.line))

        # Target end: history badge or arrowhead(s)
        if net.to_history:
            c_cls = "lsm-hist-hl" if net_hl else "lsm-hist"
            t_cls = "t lsm-hist-t-hl" if net_hl else "t lsm-hist-t"
            scene.add(*_history_badge(lx, y_tgt, net.deep_history, c_cls, t_cls, net_line))
        else:
            if has_above:
                a_cls = "lsm-fill-hl" if any(s.index < net.target_row and s.index in hl_rows for s in net.sources) else "lsm-fill"
                scene.add(_v_arrow(lx, y_tgt - 1.2, True, a_cls, net_line))
            if has_below:
                a_cls = "lsm-fill-hl" if any(s.index > net.target_row and s.index in hl_rows for s in net.sources) else "lsm-fill"
                scene.add(_v_arrow(lx, y_tgt + 1.2, False, a_cls, net_line))

    # Layer 7: row glyphs & labels
    for r in lay.rows:
        ty = r.y + fs * 0.34
        is_hl = r.index in hl_rows
        if r.kind == "state":
            if r.has_contents:
                scene.add(_fold_triangle(r.x, r.y, r.folded, "lsm-fold", r.line))
            tx = r.x + 10
            disp = f"{r.label} ..." if r.folded else r.label
            scene.add(sc.Text(tx, ty, disp, "t b", "start", r.line))
            if r.opts.get("detail"):
                box = (tx, r.y - 7, r.label_end, r.y + 7)
                scene.add(*detail_marker(box, line=r.line))
            scene.elements.append(sc.Shape(r.state_id, "state", (tx, r.y - 7, r.label_end, r.y + 7),
                                           r.line, link=r.opts.get("detail")))
        elif r.kind in ("entry", "exit"):
            tx = r.x + 4
            scene.add(sc.Text(tx, ty, r.label, "t b", "start", r.line))
            if r.action:
                ax = tx + width(r.label, fs, bold=True) + 4
                scene.add(sc.Text(ax, ty, f"/ {r.action}", "t lsm-act", "start", r.line))
            scene.elements.append(sc.Shape(f"@{r.line}", r.kind, (tx, r.y - 7, r.label_end, r.y + 7), r.line))
        elif r.kind in ("top_init", "initial"):
            cx = r.x if r.kind == "top_init" else r.x + 8
            scene.add(sc.Circle(cx, r.y, BALL_R, "lsm-fill-hl" if is_hl else "lsm-fill", r.line))
            if r.action:
                scene.add(sc.Text(cx + BALL_R + 4, ty, f"/ {r.action}", "t lsm-act", "start", r.line))
            scene.elements.append(sc.Shape(f"@{r.line}", "initial", (cx - BALL_R, r.y - 7, r.label_end, r.y + 7), r.line))
        elif r.kind == "history":
            cx = r.x + 8
            scene.add(*_history_badge(cx, r.y, r.deep_history,
                                      "lsm-hist-hl" if is_hl else "lsm-hist",
                                      "t lsm-hist-t-hl" if is_hl else "t lsm-hist-t", r.line))
            if r.action:
                scene.add(sc.Text(cx + HIST_R + 4, ty, f"/ {r.action}", "t lsm-act", "start", r.line))
            scene.elements.append(sc.Shape(f"@{r.line}", "history", (cx - HIST_R, r.y - 7, r.label_end, r.y + 7), r.line))
        elif r.kind == "on":
            if r.is_choice_parent:
                scene.add(_fold_triangle(r.x, r.y, r.folded, "lsm-fold", r.line))
            tx = r.x + (10 if r.is_choice_parent else 4)
            disp = f"{r.label} ..." if r.folded else r.label
            scene.add(sc.Text(tx, ty, disp, "t b", "start", r.line))
            if r.action and not r.folded:
                ax = tx + width(disp, fs, bold=True) + 4
                scene.add(sc.Text(ax, ty, f"/ {r.action}", "t lsm-act", "start", r.line))
            scene.elements.append(sc.Shape(f"@{r.line}", "on", (tx, r.y - 7, r.label_end, r.y + 7), r.line))
        else:  # when / else
            d_cls = "lsm-hist-hl" if is_hl else "lsm-hist"
            scene.add(_diamond(r.x, r.y, DIAMOND_R, d_cls, r.line))
            tx = r.x + 10
            disp = f"{r.label} ..." if r.folded else r.label
            scene.add(sc.Text(tx, ty, disp, "t b", "start", r.line))
            if r.action and not r.folded:
                ax = tx + width(disp, fs, bold=True) + 4
                scene.add(sc.Text(ax, ty, f"/ {r.action}", "t lsm-act", "start", r.line))
            scene.elements.append(sc.Shape(f"@{r.line}", r.kind, (r.x - DIAMOND_R, r.y - 7, r.label_end, r.y + 7), r.line))

    total_h = pad * 2 + max(1, len(lay.rows)) * ROW_H
    total_w = rail_end + pad
    scene.extents.append((0, 0, total_w, total_h))
    lay.scene = scene
    return scene, lay


# ---------------------------------------------------------------- registry

def _issues(name):
    return lambda lay: lay.issues[name]


CHECKS = [
    Check("initial", "missing initial transition at top level or in a composite state, or invalid target",
          _issues("initial")),
    Check("unreachable", "a state that no path of transitions reaches from the top-level initial transition",
          _issues("unreachable")),
    Check("history", "a transition to history of a state without a history declaration, or invalid default target",
          _issues("history")),
    Check("choice", "a choice with fewer than two branches, or a branch after 'else'", _issues("choice")),
    Check("ambiguous", "two 'on' transitions in the same state with the same trigger", _issues("ambiguous")),
]

FOLD = {"fold": "collapse the contents and substates onto this row (shown with '...')"}
TO = {"to": "target state id; omit for an internal transition (drawn as a stub with a filled square)"}
TO_REQ = {"to": "target state id"}
HIST_OPT = {"history": "enter the target state through its history marker (H or H*)"}

ELEMENTS = [
    ElementKind("state", None, "Leaf state: a row with its name (default: the id) and horizontal rail.", "state",
                {**FOLD, **HIGHLIGHT}),
    ElementKind("initial", None, "Initial transition (filled circle) at top level or inside a composite state.",
                "initial", {**TO_REQ, **HIGHLIGHT}, anonymous=True),
    ElementKind("history", None, "Shallow (H) or deep (H*, with 'deep') history pseudostate inside a composite state.",
                "history", {**TO_REQ, "deep": "deep history (H*) instead of shallow (H)", **HIGHLIGHT},
                anonymous=True, flags=("deep",)),
    ElementKind("entry", None, "Entry action of the enclosing state; label is the brief or action text.", "entry",
                HIGHLIGHT, anonymous=True),
    ElementKind("exit", None, "Exit action of the enclosing state; label is the brief or action text.", "exit",
                HIGHLIGHT, anonymous=True),
    ElementKind("on", None, "State transition (with to=<state>) or internal transition (without to=); label: "
                "TRIGGER [/ action].", "on", {**TO, **HIST_OPT, **HIGHLIGHT}, anonymous=True, flags=("history",)),
    ElementKind("when", None, "Guarded branch of a choice; label: [guard] [/ action]. Omit to= for an internal branch.",
                "when", {**TO, **HIST_OPT, **HIGHLIGHT}, anonymous=True, flags=("history",)),
    ElementKind("else", None, "Default [else] branch of a choice; optional label: / action. Omit to= for internal.",
                "else", {**TO, **HIST_OPT, **HIGHLIGHT}, anonymous=True, flags=("history",)),
]

GROUPS = [
    GroupKind("state", "State with entry/exit actions, initial/history transitions, event handlers or substates.",
              options={**FOLD, **HIGHLIGHT}),
    GroupKind("on", "Transition with a choice subtree of 'when' and 'else' branches; label is the trigger.",
              options={**FOLD, **HIGHLIGHT}, anonymous=True, flags=("fold",)),
    GroupKind("when", "Guarded choice branch that leads to a nested choice; label: [guard] [/ action].",
              options={**FOLD, **HIGHLIGHT}, anonymous=True, flags=("fold",)),
    GroupKind("else", "Default [else] branch that leads to a nested choice; optional label: / action.",
              options={**FOLD, **HIGHLIGHT}, anonymous=True, flags=("fold",)),
]

PALETTE = {"rail": "#B83B3B", "tran": "#3B78B8"}

STYLES = {
    "lsm-rail": "fill:none;stroke:{rail};stroke-width:2.5;stroke-linecap:butt",
    "lsm-rail-hl": "fill:none;stroke:{highlight};stroke-width:3;stroke-linecap:butt",
    "lsm-guide": "fill:none;stroke:{rail};stroke-width:1.1",
    "lsm-fold": "fill:{fg};stroke:none",
    "lsm-tran": "fill:none;stroke:{tran};stroke-width:1.4;stroke-linejoin:round",
    "lsm-tran-hl": "fill:none;stroke:{highlight};stroke-width:2;stroke-linejoin:round",
    "lsm-spine": "fill:none;stroke:{tran};stroke-width:1.1",
    "lsm-fill": "fill:{tran};stroke:none",
    "lsm-fill-hl": "fill:{highlight};stroke:none",
    "lsm-hist": "fill:{bg};stroke:{tran};stroke-width:1.3",
    "lsm-hist-hl": "fill:{bg};stroke:{highlight};stroke-width:1.6",
    "lsm-hist-t": "font-size:8.5px;font-weight:700;fill:{tran}",
    "lsm-hist-t-hl": "font-size:8.5px;font-weight:700;fill:{highlight}",
    "lsm-halo": "fill:none;stroke:{bg};stroke-width:5",
    "lsm-act": "fill:{muted};font-style:italic",
}

FLAGS = {
    "separate": "one vertical lane per transition instead of merging transitions to the same target into a shared net",
}

SYNTAX = """\
initial to=<state> [: action]                     machine or composite-state initial transition
state <id> [fold] [highlight] [: Name]            leaf state
state <id> [fold] [highlight] [: Name] { ... }    state with actions, transitions or substates
entry [: action]                                  entry action of the enclosing state
exit [: action]                                   exit action of the enclosing state
history [deep] to=<state> [: action]              shallow (H) or deep (H*) history default transition
on [to=<state>] [history] [highlight] : EVENT [/ action]   transition (omit to= for internal stub)
on [fold] : EVENT { when ...; else ... }          guarded choice under a trigger
when [to=<state>] [history] : [guard] [/ action]  guarded branch (add { ... } for a nested choice)
else [to=<state>] [history] [: / action]          default [else] branch (add { ... } for a nested choice)"""

EXAMPLE = """\
lsm
size tall
# Climate sensor: operating modes with history, folding, internal transition and choice
initial to=active : boot
state active : Active {
  entry : enable scheduler
  initial to=sensing
  history deep to=sensing
  on to=low_power : battery low
  state sensing fold : Sensing {
    initial to=sleep
    state sleep {
      on to=sample : RTC alarm
    }
    state sample {
      on to=sleep : done
      on to=upload : backlog ready
    }
  }
  state upload : Uploading {
    entry : start BLE
    exit : stop BLE
    on : TICK / poll radio
    on : ack {
      when : [more] / next record
      else to=sensing
    }
  }
}
state low_power : Low power {
  entry : deep sleep
  on to=active history : battery ok
}
"""

DOC = """\
Linear statechart notation (Samek): hierarchical state machines as an outline
of indented state rails and vertical transition lanes, with no 2D layout.

Each state is a row with a horizontal rail; its entry/exit actions, initial
and history transitions, event handlers and substates follow directly beneath
it in fixed depth-first order. Transitions run right into automatic vertical
lanes and end on the target state's rail; transitions to the same target share
one lane with junction dots (use the flag `separate` for one lane each).
Internal transitions (without `to=`) end in a short stub with a filled square.

`fold` collapses a composite state or choice (`...`) and redirects incoming
transitions onto the folded state's rail. `highlight` emphasises a state (and
its transitions) or a single transition. Based on Miro Samek's Linear
Statechart Notation (https://doi.org/10.5281/zenodo.24519411)."""

GUIDE = """\
Choose `lsm` over `state` for deeply nested or transition-heavy hierarchical
state machines where 2D box-in-box layout becomes cluttered. Keep `state` for
small conceptual machines (up to about 10 states) where 2D shape conveys a
cycle or main path at a glance.

Size: each row takes 24 px, so `size medium` (720 x 540 px) holds about 21
rows and `size tall` (720 x 1000 px) about 40 rows. Use `fold` on composite
states to draw a high-level overview, and `detail=` to link to a diagram of
a folded substate."""

TYPE = DiagramType("lsm", DOC, ELEMENTS, [], GROUPS, CHECKS, build=build, example=EXAMPLE, guide=GUIDE,
                   syntax=SYNTAX, flags=FLAGS, palette=PALETTE, styles=STYLES, element_options={},
                   connection_options={})
