# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""UML state machine diagrams: states with internal activities, pseudo-states, transitions and composite
states."""
from __future__ import annotations

import re

from ..labels import Block
from ..place import layered
from ..registry import HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind, Symbol
from ..scene import Circle, Polygon
from ..theme import ROUND
from . import uml


def initial(o, g):
    return Symbol([Circle(0, 0, 7, "sym-f")], {}, (-7, -7, 7, 7), round=True)


def final(o, g):
    return Symbol([Circle(0, 0, 9), Circle(0, 0, 5, "sym-f")], {}, (-9, -9, 9, 9), round=True)


def choice(o, g):
    return Symbol([Polygon([(0, -11), (11, 0), (0, 11), (-11, 0)])], {}, (-11, -11, 11, 11), round=True)


def content(el):
    lines = el.label or [el.id]
    return [[Block(lines[:1], "b")], [Block(lines[1:])] if lines[1:] else []]


def pseudo(name, make, doc):
    return ElementKind(name, make, doc, "", auto_ports=True, label_order=("e", "w", "ne", "nw", "se", "sw", "n",
                                                                              "s"))


ELEMENTS = [
    ElementKind("state", uml.box(5, 2, rx=10, cls="sym-s"), "State: the first label line is the name (default: the "
                "id); further lines are internal activities: entry / ..., do / ..., exit / ..., or event / action.",
                options=HIGHLIGHT, auto_ports=True, content=content),
    pseudo("initial", initial, "Initial pseudo-state: where the machine, or its composite state, starts; one "
           "transition without a trigger leaves it."),
    pseudo("final", final, "Final state: the machine, or its composite state, has finished."),
    pseudo("choice", choice, "Choice: the guards of the outgoing transitions select the next state; [else] "
           "takes the rest."),
    uml.NOTE,
]

CONNECTIONS = uml.named([
    ConnectionKind("transition", "from state a to b; label: event [guard] / action, each part optional; "
                   "a -> a is a self-transition; a or b may be a composite state", head="open", label_on_line=True,
                   to_groups=True),
    uml.ATTACH,
])

GROUPS = [GroupKind("state", "composite state: a frame around its substates, with its own initial state",
                    "composite")]


# ---------------------------------------------------------------- semantic checks

TRIGGER = re.compile(r"^([^\[/]*)(?:(\[[^\]]*\])\s*)?(?:/.*)?$")


def trigger(r):
    """(event, guard) of a transition label; empty strings where a part is missing."""
    s = " ".join(r.conn.label)
    m = TRIGGER.match(s.strip())
    return (m.group(1).strip(), m.group(2) or "") if m else (s, "")


def transitions(layout):
    return [r for r in layout.connections if r.kind == "transition"]


def outgoing(layout, p):
    return [r for r in transitions(layout) if r.a.el is p]


def check_initial(layout):
    blocks = {}
    for p in layout.elements.values():
        if p.kind.name == "initial":
            blocks.setdefault(p.el.group, []).append(p)
            out, into = outgoing(layout, p), [r for r in transitions(layout) if r.b.el is p]
            if len(out) != 1 or into:
                yield p.line, f"initial {p.id} has {len(out)} outgoing and {len(into)} incoming transitions", \
                    "give it exactly one outgoing transition and no incoming one"
            elif any(trigger(r)[0] for r in out):
                yield out[0].line, f"{out[0].name} leaves an initial state with a trigger", \
                    "remove the event; an action (/ action) is allowed"
    if None not in blocks and layout.elements:
        first = min(layout.elements.values(), key=lambda p: p.line)
        yield first.line, "the diagram has no initial state", "add 'initial start' and a transition to the first state"
    for ps in blocks.values():
        for p in ps[1:]:
            yield p.line, f"initial {p.id} is the second initial state of its region", "remove one of them"


def check_reachable(layout):
    """From the initial states of the top level; a composite state is entered at its initial state, and
    its outgoing transitions leave from any of its substates."""
    groups = layout.model.groups

    def inside(v):  # v and the elements and groups within it
        return [v] + [x for m in groups[v].members for x in inside(m)] if v in groups else [v]

    reached = {p.id for p in layout.elements.values() if p.kind.name == "initial" and p.el.group is None}
    if not reached:
        return
    grew = True
    while grew:
        grew = False
        for r in transitions(layout):
            b = r.b.el.id
            if b not in reached and any(v in reached for v in inside(r.a.el.id)):
                reached |= {b} | {m for m in groups[b].members if layout.elements.get(m) and
                                  layout.elements[m].kind.name == "initial"} if b in groups else {b}
                grew = True
    for p in layout.elements.values():
        if p.id not in reached and p.kind.name != "note":
            yield p.line, f"{p.kind.name} {p.id} cannot be reached from the initial state", \
                f"add a transition to {p.id} or remove it"


def check_final(layout):
    for r in transitions(layout):
        if r.a.el.kind.name == "final":
            yield r.line, f"{r.name} leaves final state {r.a.el.id}", "remove it, or make the end a state"


def check_choice(layout):
    for p in layout.elements.values():
        if p.kind.name != "choice":
            continue
        out = outgoing(layout, p)
        if len(out) < 2:
            yield p.line, f"choice {p.id} has {len(out)} outgoing transitions", \
                "give it two or more with guards, or replace it by a transition"
        for r in out:
            event, guard = trigger(r)
            if event or not guard:
                yield r.line, f"{r.name} leaves a choice without a guard alone", \
                    "write only a guard: ': [condition]' or ': [else]'"


def check_ambiguous(layout):
    for p in layout.elements.values():
        if p.kind.name in ("state", "initial"):
            seen = {}
            for r in outgoing(layout, p):
                key = trigger(r)
                if key in seen:
                    what = " ".join(filter(None, key)) or "no trigger"
                    yield r.line, f"{r.name} and line {seen[key]} leave {p.id} on the same {what}", \
                        "add a guard [condition] that tells them apart, or merge them"
                seen.setdefault(key, r.line)


CHECKS = [
    Check("initial", "no initial state at the top level, two in one region, or an initial state without "
          "exactly one outgoing transition without event", check_initial),
    Check("unreachable", "a state that no path of transitions reaches from an initial state", check_reachable),
    Check("final", "a transition out of a final state", check_final),
    Check("choice", "a choice with fewer than two outgoing transitions, or one without a guard alone",
          check_choice),
    Check("ambiguous", "two transitions out of one state with the same event and guard", check_ambiguous),
    uml.CHECK_ATTACH,
]

EXAMPLE = """\
state
size tall
initial start
state sleep : Sleeping | entry / RTC alarm in 60 s
state work : Working {
  initial w0
  state measure : Measuring
    | entry / power on SHT40
    | exit / power off
  choice changed
  state store : Storing | do / append record
  transition w0 -> measure
  transition measure -> changed : done
  transition changed -> store : [delta > 0.2 K]
  transition measure -> measure : retry [CRC error]
}
final off
transition start -> sleep
transition sleep -> work : RTC alarm
transition changed -> sleep : [else]
transition store -> sleep : written
transition work -> off : battery low
"""

DOC = """\
UML state machine diagrams: states, initial and final states, choices and
transitions labelled `event [guard] / action`. The first label line of a
state is its name; further lines are internal activities (entry /, do /,
exit /), one per continuation line (| ...). A state box grows with its
content.

`state <id> : Name { ... }` is a composite state: a frame around its
substates, with its own initial state. Transitions connect states and
pseudo-states, also across the frame of a composite state; a -> a is a
self-transition, drawn as a loop beside the state.

The placer lays the machine out from top to bottom along the transitions.
Write the main path first: the placer keeps the direction of the first
transition of each cycle."""

STYLES = {**uml.STYLES, **uml.solid("transition"), "composite": "fill:none;stroke:{fg};stroke-width:1.5"}

TYPE = DiagramType("state", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, placer=layered, example=EXAMPLE, flags={},
                   styles=STYLES, element_options={}, connection_options={}, down=True,
                   corner_radius=ROUND)
