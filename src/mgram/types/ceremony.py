# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Security ceremonies (Ellison): people and devices as lanes in trust zones, messages in source order.

The layout is that of sequence; a zone frames neighbouring lanes.
"""
from __future__ import annotations

from dataclasses import replace

from .. import scene as sc
from ..dsl import MgramError
from ..geometry import lbox
from ..labels import Label, label_size
from ..registry import Check, ConnectionKind, DiagramType, GroupKind
from ..theme import line_styles
from . import sequence as sq
from .dfd import PALETTE, STYLES as DFD_STYLES

PAD = 12  # zone border to the lanes and notes in it
APART = 16  # between the borders of two zones
MAX_MSGS = 15
VERBS = {"read", "write", "send", "get", "set", "give", "pass", "show", "scan", "enter", "type", "request",
         "respond", "reply", "confirm", "check", "verify", "transfer"}


def zones(model):
    """Zone groups as (group, lane ids); rejects what a zone does not hold."""
    out = []
    for g in model.groups.values():
        if g.parent:
            raise MgramError(f"zone {g.id}: zones do not nest; a lane has one zone", g.line)
    for g in model.groups.values():
        for m in g.members:
            e = model.elements[m]
            if e.kind not in ("lane", "human"):
                raise MgramError(f"{e.kind}: a zone holds lanes only; write it after the zones", e.line)
        if not g.members:
            raise MgramError(f"zone {g.id} has no lanes", g.line)
        out.append((g, list(g.members)))
    for c in model.connections:
        if c.group:
            raise MgramError(f"{c.name}: a zone holds lanes only; write messages after the zones", c.line)
        if c.a.id == c.b.id:
            raise MgramError(f"{c.name} stays in one lane; write a note", c.line)
    return out


def build(model, dtype, theme, title="diagram"):
    if not any(e.kind in ("lane", "human") for e in model.elements.values()):
        raise MgramError("a ceremony needs a lane: 'lane <id> [: label]' or 'human <id> [: label]'", 1)
    zs = zones(model)
    reach = []
    flat = replace(model, groups={}, elements={k: replace(e, group=None) for k, e in model.elements.items()})

    def prepare(lay):
        lay.zones = [(g, [i for i, l in enumerate(lay.lanes) if l.el.id in ids]) for g, ids in zs]
        n, zone = len(lay.lanes), {}
        left, right = [l.w / 2 for l in lay.lanes], [l.w / 2 for l in lay.lanes]
        for r in lay.rows:
            if r.kind == "note":
                lo, hi = sq.extents(lay, r)
                left[lo[0]], right[hi[0]] = max(left[lo[0]], -lo[1]), max(right[hi[0]], hi[1])
        for g, ix in lay.zones:
            zone.update(dict.fromkeys(ix, g.id))
            extra = label_size(g.label, theme, True)[0] + 12 - 2 * PAD - left[ix[0]] - right[ix[-1]]
            if ix[0] < ix[-1]:
                lay.need.append((ix[0], ix[-1], extra))
            else:
                right[ix[0]] += max(0, extra)
        for i in range(n - 1):
            a, b = zone.get(i), zone.get(i + 1)
            if a != b:
                lay.need.append((i, i + 1, right[i] + left[i + 1] + PAD * ((a is not None) + (b is not None))
                                 + APART))
        reach[:] = left, right

    def under(scene, lay, labels):
        left, right = reach
        lh = max((label_size(g.label, theme, True)[1] for g, _ in lay.zones if g.label), default=0)
        y0 = -8 - (lh + 8 if lh else 0)  # the heads start at 0
        for g, ix in lay.zones:
            x0 = lay.lanes[ix[0]].x - left[ix[0]] - PAD
            x1 = lay.lanes[ix[-1]].x + right[ix[-1]] + PAD
            box = (x0, y0, x1, lay.end + 6)
            scene.add(sc.Rect(*box, "boundary", line=g.line))
            scene.extents.append(box)  # no scene frame: message labels cross zones, notes sit in them
            if g.label:
                w, h = label_size(g.label, theme, True)
                labels.append(Label(lbox(x0 + 6, box[1] + 4, w, h), g.label, "start", "muted", True, g.id, g.line))

    return sq.build(flat, dtype, theme, title, prepare, under)


# ---------------------------------------------------------------- semantic checks

def msgs(lay):
    return [r for r in lay.rows if r.kind == "msg"]


def check_zone(lay):
    for g, _ in lay.zones:
        if not g.label:
            yield g.line, f"zone {g.id} has no label", "name the trust zone after ':'"


def check_label(lay):
    for r in msgs(lay):
        if not r.src.label:
            yield r.src.line, f"{r.name} has no content", "name what is passed after ':'"


def check_verb(lay):
    for r in msgs(lay):
        t = " ".join(r.src.label).strip().lower().rstrip(".")
        if t in VERBS:
            yield (r.src.line, f"{r.name} is labelled with the verb '{t}'",
                   "name what is passed, a noun: 'Pairing key', not 'send'")


def check_count(lay):
    ms = msgs(lay)
    if len(ms) > MAX_MSGS:
        r = ms[MAX_MSGS]
        yield (r.src.line, f"{len(ms)} messages, more than {MAX_MSGS}",
               "split the ceremony into phases, one diagram each")


NOTE_OPTIONS = {k: v.replace("participant(s)", "lane(s)").replace("participant", "lane")
                for k, v in sq.NOTE_OPTIONS.items()}

CHECKS = [
    Check("zone-label", "a zone without a label", check_zone),
    Check("message-label", "a message without content", check_label),
    Check("message-verb", "a message labelled with a bare verb instead of what is passed", check_verb),
    Check("messages", f"more than {MAX_MSGS} messages", check_count),
    Check("unused", "a lane without messages", sq.check_unused),
]

ELEMENTS = [
    sq.kind("lane", "A lifeline with a box: a device, service or object such as a printed label.", "lane"),
    sq.kind("human", "A lifeline with a stick figure: a person who carries, reads or types something.",
            "human"),
    sq.kind("note", "A note in a row of its own: what a person must know or check; exactly one of over=, "
            "left=, right=.", "note", NOTE_OPTIONS, True),
    sq.kind("divider", "A double line across all lifelines with an optional label: a new phase.", "divider",
            anonymous=True),
]

CONNECTIONS = [ConnectionKind("msg", "message from a to b; the label names what is passed, a noun")]

GROUPS = [GroupKind("zone", "trust zone: a dashed red frame around neighbouring lanes that share one trust "
                    "boundary", style="boundary", anonymous=True)]

STYLES = {**{k: v for k, v in sq.STYLES.items() if k in ("head", "actor", "lifeline", "note", "divider")},
          **line_styles("msg", "fg", 1.3), "boundary": DFD_STYLES["boundary"]}

SYNTAX = """\
lane|human <id> [detail=<file>] [: label]
zone [<id>] [: label] {     ... lanes ...     }
msg <a> -> <b> [: content]
note over=<id>[,<id>]|left=<id>|right=<id> : text
divider [: label]
Lanes stand in source order; the lanes of a zone are neighbours."""

EXAMPLE = """\
ceremony
lane cloud : Cloud backend
zone : On site {
  human tech : Technician
  lane app : Phone app
}
zone : Sensor node {
  lane fw : Firmware
}
lane tag : Device label | QR code
msg tag -> tech : Device key
msg tech -> app : Device key | camera scan
note over=tech : checks the room number
msg app -> fw : Pairing request
msg fw -> app : Node ID
msg app -> cloud : Node ID, room
divider : first reading
msg fw -> cloud : Reading | over gateway
"""

DOC = """\
Security ceremonies after Ellison: who, people and devices, passes what to
whom across trust zones. A ceremony is a sequence diagram reduced to
messages: lanes side by side, messages top to bottom, both in the order of
the source; there are no calls, replies, activations or fragments. A person
is a lane of its own (human), and what a person reads, carries or types is a
message: the human steps are why the ceremony is drawn.

A zone is a dashed frame around neighbouring lanes that share one trust
boundary; a lane outside a zone is a party of its own. Zones do not nest.
A message names what is passed, a noun ("Device key"), not a verb; a note
says what a person must know or check.

Size: as for sequence, a row of a one-line message takes about 28 px. Size
medium (720 x 540 px) holds about 5 lanes and 14 messages, large about 7
lanes and 15 messages. Beyond 15 messages, split the ceremony into phases."""

TYPE = DiagramType(
    "ceremony", DOC, ELEMENTS, CONNECTIONS, GROUPS, CHECKS, build=build, example=EXAMPLE, syntax=SYNTAX,
    flags={"numbered": "number the messages that have a label"}, palette=PALETTE, styles=STYLES,
    element_options={}, connection_options={})
