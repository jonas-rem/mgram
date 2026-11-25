"""Shared line-based DSL: source text -> Model, independent of the diagram type."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SIZES = ("small", "medium", "large", "tall")
NUM = r"-?\d+(?:\.\d+)?"
POINT_RE = re.compile(rf"^({NUM}),({NUM})$")
ID_RE = re.compile(r"^\w+$")
REF_RE = re.compile(r"^(\w+)(?:\.(\w+))?$")
FLAG_WORDS = {"highlight"}  # never an id: `field highlight bits=8` is a field without an id
ANON = "@"  # id prefix of a unit written without an id; `@12` is the unit in line 12


class MultigramError(ValueError):
    def __init__(self, message, line=None):
        super().__init__(f"line {line}: {message}" if line else message)
        self.message, self.line = message, line


@dataclass
class Element:
    kind: str
    id: str
    at: tuple | None
    opts: dict
    label: list
    line: int
    group: str | None = None


@dataclass
class Ref:
    id: str
    port: str | None

    def __str__(self):
        return self.id + (f".{self.port}" if self.port else "")


@dataclass
class Connection:
    kind: str
    a: Ref
    b: Ref
    vias: list
    opts: dict
    label: list
    line: int
    group: str | None = None

    @property
    def name(self):
        return f"{self.kind} {self.a} -> {self.b}"


@dataclass
class Group:
    kind: str
    id: str
    opts: dict
    label: list
    line: int
    parent: str | None = None
    members: list = field(default_factory=list)  # element and group ids


@dataclass
class Text:
    at: tuple
    label: list
    line: int


@dataclass
class Model:
    type: str
    flags: set = field(default_factory=set)
    elements: dict = field(default_factory=dict)
    connections: list = field(default_factory=list)
    groups: dict = field(default_factory=dict)
    texts: list = field(default_factory=list)
    size: str = "medium"
    size_line: int = 1
    allows: dict = field(default_factory=dict)  # check -> (reason, line)
    aligns: list = field(default_factory=list)  # ([element id], line): centres on one axis along the flow
    duplicates: list = field(default_factory=list)  # (element, line of the first use of its id)


def split_label(s):
    return [t.strip().replace(r"\|", "|") for t in re.split(r"(?<!\\)\|", s or "") if t.strip()]


def point(tok, n):
    m = POINT_RE.match(tok)
    if not m:
        raise MultigramError(f"expected a point X,Y, got '{tok}'", n)
    return float(m.group(1)), float(m.group(2))


def options(tokens, n):
    """Tokens -> (at, opts); `at X,Y` may stand anywhere among the options."""
    at, opts, it = None, {}, iter(tokens)
    for tok in it:
        if tok == "at":
            at = point(next(it, ""), n)
            continue
        k, eq, v = tok.partition("=")
        if not ID_RE.match(k) or (eq and not v):
            raise MultigramError(f"unexpected '{tok}' (options are key=value or a bare flag)", n)
        opts[k] = v if eq else True
    return at, opts


def ref(tok, n):
    m = REF_RE.match(tok)
    if not m:
        raise MultigramError(f"expected <id> or <id>.<port>, got '{tok}'", n)
    return Ref(m.group(1), m.group(2))


def unit_id(toks, n, flags=FLAG_WORDS):
    """(id, option tokens) of an element or group; without an id the kind stands alone or options follow."""
    if len(toks) < 2 or "=" in toks[1] or toks[1] in flags:
        return f"{ANON}{n}", toks[1:]
    if not ID_RE.match(toks[1]):
        raise MultigramError(f"'{toks[1]}' is not an id (letters, digits and _) or an option key=value", n)
    return toks[1], toks[2:]


def anonymous(unit):
    return unit.id.startswith(ANON)


def parse(text):
    """Parse the shared syntax. Kinds, options and ids used twice are checked later by `validate`."""
    rows = []
    for n, r in enumerate(text.splitlines(), 1):
        r = r.strip()
        if r.startswith("|") and rows:  # continues the label of the statement before
            m, prev = rows[-1]
            if ":" not in prev or prev.endswith(("{", "}")):
                raise MultigramError("a line that starts with '|' continues a label; the statement before "
                                     "has none (write ': label' there)", n)
            rows[-1] = (m, f"{prev} {r}")
        elif r and not r.startswith("#"):
            rows.append((n, r))
    if not rows:
        raise MultigramError("empty diagram; the first line names the diagram type", 1)
    n0, first = rows[0]
    words = first.split()
    model = Model(words[0], set(words[1:]))
    from . import registry
    dtype = registry.types().get(model.type)
    stack, ids = [], {}

    def claim(i, n):
        if i in ids:
            raise MultigramError(f"id '{i}' already used in line {ids[i]}", n)
        ids[i] = n

    for n, row in rows[1:]:
        if row == "}":
            if not stack:
                raise MultigramError("'}' without an open group", n)
            stack.pop()
            continue
        head, colon, lab = row.partition(":")
        opens = (lab if colon else head).rstrip().endswith("{")
        if opens:
            if colon:
                lab = lab.rstrip()[:-1]
            else:
                head = head.rstrip()[:-1]
        head = re.sub(r"\s*->\s*", " -> ", re.sub(r"\s*,\s*", ",", head.strip()))
        label, toks = split_label(lab), head.split()
        word = toks[0] if toks else ""
        if not word:
            raise MultigramError("statement without a kind", n)
        parent = stack[-1] if stack else None
        if opens:
            gid, rest = unit_id(toks, n, FLAG_WORDS | registry.flag_words(dtype, word, group=True))
            at, opts = options(rest, n)
            if at:
                raise MultigramError("a group takes no 'at'; its frame encloses its members", n)
            claim(gid, n)
            model.groups[gid] = Group(word, gid, opts, label, n, parent)
            if parent:
                model.groups[parent].members.append(gid)
            stack.append(gid)
        elif word == "size":
            if len(toks) != 2 or toks[1] not in SIZES:
                raise MultigramError(f"expected 'size {'|'.join(SIZES)}'", n)
            model.size, model.size_line = toks[1], n
        elif word == "allow":
            if len(toks) != 2 or not label:
                raise MultigramError("expected 'allow <check> : reason'", n)
            model.allows[toks[1]] = (" ".join(label), n)
        elif word == "align":
            if len(toks) < 3 or label:
                raise MultigramError("expected 'align <id> <id> ...'", n)
            model.aligns.append((toks[1:], n))
        elif word == "text":
            if len(toks) != 3 or toks[1] != "at" or not label:
                raise MultigramError("expected 'text at X,Y : label'", n)
            model.texts.append(Text(point(toks[2], n), label, n))
        elif len(toks) >= 4 and toks[2] == "->":
            vias, rest = [], toks[4:]
            if rest and rest[0] == "via":
                rest = rest[1:]
                while rest and POINT_RE.match(rest[0]):
                    vias.append(point(rest.pop(0), n))
                if not vias:
                    raise MultigramError("'via' needs points X,Y X,Y (no spaces inside a point)", n)
            at, opts = options(rest, n)
            if at or "via" in opts:
                raise MultigramError("unexpected 'at' or 'via' (write: a -> b via X,Y X,Y [options])", n)
            model.connections.append(Connection(word, ref(toks[1], n), ref(toks[3], n), vias, opts, label, n,
                                                parent))
        else:
            eid, rest = unit_id(toks, n, FLAG_WORDS | registry.flag_words(dtype, word))
            at, opts = options(rest, n)
            if eid in ids:
                model.duplicates.append((Element(word, eid, at, opts, label, n, parent), ids[eid]))
                continue
            claim(eid, n)
            model.elements[eid] = Element(word, eid, at, opts, label, n, parent)
            if parent:
                model.groups[parent].members.append(eid)
    if stack:
        raise MultigramError(f"group '{stack[-1]}' is not closed with '}}'", model.groups[stack[-1]].line)
    return model


def validate(model, dtype, checks):
    """Reject kinds, options, flags and allows that the diagram type does not register."""
    for e, first in model.duplicates:
        k = dtype.elements.get(e.kind)
        use = f"id '{e.id}' already used in line {first}"
        if k and k.anonymous and k.options:
            label = f" : {' | '.join(e.label)}" if e.label else ""
            use += f"; {e.kind} takes no id: write " + " or ".join(f"'{e.kind} {o}={e.id}{label}'" for o in k.options)
        raise MultigramError(use, e.line)
    bad = model.flags - set(dtype.flags)
    if bad:
        raise MultigramError(f"{dtype.name} has no flag {', '.join(sorted(bad))} "
                            f"(flags: {', '.join(dtype.flags) or 'none'})", 1)
    for e in model.elements.values():
        k = dtype.elements.get(e.kind)
        if not k:
            raise MultigramError(f"unknown statement '{e.kind}' ({dtype.vocabulary()})", e.line)
        if anonymous(e) and not k.anonymous:
            raise MultigramError(f"expected '{e.kind} <id> [at X,Y] [options] [: label]' "
                                f"or '{e.kind} <a> -> <b>'", e.line)
        unknown = set(e.opts) - set(k.all_options(dtype))
        if unknown:
            raise MultigramError(f"{e.kind} has no option {', '.join(sorted(unknown))} "
                                f"(options: {', '.join(k.all_options(dtype))})", e.line)
    for c in model.connections:
        k = dtype.connections.get(c.kind)
        if not k:
            raise MultigramError(f"unknown connection kind '{c.kind}' ({dtype.vocabulary()})", c.line)
        unknown = set(c.opts) - set(k.all_options(dtype))
        if unknown:
            raise MultigramError(f"{c.kind} has no option {', '.join(sorted(unknown))} "
                                f"(options: {', '.join(k.all_options(dtype)) or 'none'})", c.line)
        for r in (c.a, c.b):
            if k.to_groups and r.id in model.groups:
                if r.port not in (None, "n", "e", "s", "w"):
                    raise MultigramError(f"the frame of {r.id} takes .n, .e, .s or .w, not .{r.port}", c.line)
            elif r.id not in model.elements:
                raise MultigramError(f"unknown element '{r.id}'" + (f" ({c.kind} ends at an element, not at a group)"
                                                                    if r.id in model.groups else ""), c.line)
    for g in model.groups.values():
        k = dtype.groups.get(g.kind)
        if not k:
            raise MultigramError(f"unknown group kind '{g.kind}' (groups: {', '.join(dtype.groups) or 'none'})",
                                g.line)
        if anonymous(g) and not k.anonymous:
            raise MultigramError(f"expected '{g.kind} <id> [options] [: label] {{'", g.line)
        unknown = set(g.opts) - set(k.all_options(dtype))
        if unknown:
            raise MultigramError(f"{g.kind} has no option {', '.join(sorted(unknown))} "
                                f"(options: {', '.join(k.all_options(dtype)) or 'none'})", g.line)
    seen = {}
    for ids, n in model.aligns:
        if not dtype.placer:
            raise MultigramError(f"align needs the placer: {dtype.name} has none", n)
        for i in ids:
            if i not in model.elements:
                raise MultigramError(f"align: unknown element '{i}'", n)
            if i in seen:
                raise MultigramError(f"align: '{i}' is already aligned in line {seen[i]}", n)
            seen[i] = n
        if len({model.elements[i].group for i in ids}) > 1:
            raise MultigramError("align: the elements must share one group (or none)", n)
    for name, (_, n) in model.allows.items():
        if name not in checks:
            raise MultigramError(f"allow: unknown check '{name}' (checks: {', '.join(checks)})", n)
