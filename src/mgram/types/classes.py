# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""UML class diagrams: classes, interfaces, enumerations and structs with their members, and the relations
between them."""
from __future__ import annotations

from ..labels import Block
from ..place import layered
from ..registry import END_LABELS, HIGHLIGHT, Check, ConnectionKind, DiagramType, ElementKind, GroupKind
from ..theme import ROUND
from . import uml

STEREOTYPES = {"interface": "interface", "enum": "enumeration", "struct": "struct"}


def is_operation(member):
    """An operation has parentheses without a preceding ':' (so 'id: str (PK)' stays an attribute)."""
    return "(" in member and ":" not in member.split("(", 1)[0]


def members(el):
    """(attributes, operations) of a class."""
    rest = (el.label or [el.id])[1:]
    return [m for m in rest if not is_operation(m)], [m for m in rest if is_operation(m)]


def content(el):
    name = (el.label or [el.id])[0]
    head = [Block([f"«{STEREOTYPES[el.kind]}»"], "small")] if el.kind in STEREOTYPES else []
    head.append(Block([name], "b i" if "abstract" in el.opts else "b"))
    if el.kind == "enum":
        return [head, [Block(el.label[1:])] if el.label[1:] else []]
    attrs, ops = members(el)
    return [head, [Block(attrs)] if attrs else [], [Block(ops)] if ops else []]


def kind(name, doc, options=None):
    return ElementKind(name, uml.box(cls="sym-s"), f"{doc} The first label line is the name (default: the id); "
                       "each further line is a member.", "", {**HIGHLIGHT, **(options or {})}, auto_ports=True, content=content)


ELEMENTS = [
    kind("class", "Class; members with '(' and no preceding ':' are operations, the others attributes, each in its "
         "own compartment.", {"abstract": "abstract class: the name in italics"}),
    kind("interface", "Interface, marked «interface»: usually operations only."),
    kind("enum", "Enumeration, marked «enumeration»: one literal per line."),
    kind("struct", "Plain data structure (C struct), marked «struct»: attributes only."),
    uml.NOTE,
]

CONNECTIONS = uml.named([
    ConnectionKind("inherits", "a is a kind of b (generalisation): hollow triangle at b; b sits above a",
                   head="triangle", reverse=True),
    ConnectionKind("realizes", "a implements interface b: dashed, hollow triangle at b; b sits above a",
                   head="triangle", reverse=True),
    ConnectionKind("association", "a and b know each other; the label names the relation", options=END_LABELS),
    ConnectionKind("directed", "a knows b, b does not know a (navigable association): open arrow at b",
                   head="open", options=END_LABELS),
    ConnectionKind("aggregation", "a holds b, which lives on without a: hollow diamond at a", tail="diamond",
                   options=END_LABELS),
    ConnectionKind("composition", "a owns b, which lives and dies with a: filled diamond at a",
                   tail="filled-diamond", options=END_LABELS),
    ConnectionKind("dependency", "a uses b, e.g. as a parameter or to create it: dashed, open arrow at b; the "
                   "label may name it («create»)", head="open"),
    uml.ATTACH,
])


# ---------------------------------------------------------------- semantic checks

def generalisations(layout):
    return [r for r in layout.connections if r.kind in ("inherits", "realizes")]


def check_cycle(layout):
    up = {}
    for r in generalisations(layout):
        up.setdefault(r.a.el.id, []).append(r)
    reported = set()
    for start in up:
        stack = [(start, [])]
        while stack:
            v, path = stack.pop()
            for r in up.get(v, []):
                if r.b.el.id == start:
                    cyc = path + [r]
                    key = frozenset(id(x) for x in cyc)
                    if key not in reported:
                        reported.add(key)
                        names = " -> ".join([start] + [x.b.el.id for x in cyc])
                        yield min(x.line for x in cyc), f"inheritance cycle {names}", "remove one of these lines"
                elif r not in path and len(path) < len(up):
                    stack.append((r.b.el.id, path + [r]))


def check_kind(layout):
    for r in generalisations(layout):
        a, b = r.a.el.kind.name, r.b.el.kind.name
        if "enum" in (a, b):
            yield r.line, f"{r.name}: an enum takes no part in inheritance", "remove the line or change the kind"
        elif r.kind == "realizes" and b != "interface":
            yield r.line, f"{r.name}: {b} {r.b.el.id} is not an interface", "write inherits, or make it an interface"
        elif r.kind == "inherits" and b == "interface" and a != "interface":
            yield r.line, f"{r.name}: a {a} implements an interface", "write realizes"
        elif r.kind == "inherits" and a == "interface":
            yield r.line, f"{r.name}: an interface inherits only from interfaces", "change the kind of either end"


def check_members(layout):
    for p in layout.elements.values():
        if p.kind.content is not content:
            continue
        attrs, ops = members(p.el)
        names = [m.lstrip("+-#~ ").split(":")[0].strip() for m in attrs] + [" ".join(m.split()) for m in ops]
        for n in sorted({n for n in names if names.count(n) > 1}):
            yield p.line, f"{p.kind.name} {p.id} has member '{n}' twice", "remove or rename one of them"


def check_bare_member(layout):
    for p in layout.elements.values():
        if p.kind.content is not content or p.kind.name == "enum":
            continue
        attrs, ops = members(p.el)
        if not any(":" in m for m in attrs + ops):
            continue
        for m in attrs:
            if ":" not in m:
                yield p.line, f"{p.kind.name} {p.id} has attribute '{m}' without ':' (possible unescaped '|')", \
                    "add ': type', or escape '|' as '\\|' if it continues the member above"


CHECKS = [
    Check("inherit-cycle", "inherits or realizes lines that form a cycle", check_cycle),
    Check("inherit-kind", "an enum in inheritance, realizes to a non-interface, or inherits where realizes "
          "belongs", check_kind),
    Check("duplicate-member", "an attribute name, or an operation with the same signature, twice in one "
          "element", check_members),
    Check("bare-member", "an attribute without ':' alongside typed members (often an unescaped '|')",
          check_bare_member),
    uml.CHECK_ATTACH,
]

EXAMPLE = """\
class
interface sensor : Sensor
  | + init(): int
  | + read(m: Measurement*): int
class sht40 : Sht40
  | - addr: uint8_t
  | + read(m: Measurement*): int
struct meas : Measurement
  | + temp_mc: int32_t
  | + rh_pm: uint16_t
enum status : SensorStatus | OK | BUSY | FAULT
realizes sht40 -> sensor
dependency sensor -> meas
directed sht40 -> status to=1
note hint : the driver owns | no heap memory
attach hint -> sht40
"""

DOC = """\
UML class diagrams: classes, interfaces, enumerations and structs with
attributes and operations, and their relations. The first label line is
the name; each further line is a member. A line with '(' and no ':' before
it is an operation; all other members (including typed attributes with
trailing annotations like 'id: str (PK)') are attributes. Write one member
per line with continuation lines (| ...), and escape literal '|' in union
types as '\\|'. The box grows with its content.

The placer lays the diagram out from top to bottom; a parent (inherits,
realizes) sits above its children. Write a whole before its parts
(composition a -> b, aggregation a -> b). Lines attach to the side that
faces the other end; .n, .e, .s or .w select a side. from= and to= put a
multiplicity or role at the ends of an association, aggregation or
composition."""

TYPE = DiagramType(
    "class", DOC, ELEMENTS, CONNECTIONS, [GroupKind("package", "a namespace or module: a frame around its members",
                                                    "package")], CHECKS, placer=layered, example=EXAMPLE, flags={},
    styles={**uml.STYLES, **uml.dashed("realizes", "dependency"), **uml.solid("inherits", "association", "directed",
                                                                            "aggregation", "composition")},
    element_options={}, connection_options={}, down=True, corner_radius=ROUND)
