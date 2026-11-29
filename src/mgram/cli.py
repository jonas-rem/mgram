# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

"""Command line: render, freeze, types, help, catalog. Run 'mgram help' for a quick start; AI agents: run 'mgram help -v' and 'mgram help -v <type>'.

Exit codes: 0 no finding, 1 findings, 2 syntax, usage or output error."""
from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
from pathlib import Path

from . import catalog, check, diagram_types, freeze, get_type, grid, render
from .dsl import MgramError
from .place import HELP as PLACER_HELP
from .refs import REF
from .registry import DETAIL, SIDES
from .theme import DEFAULT, load


def write_outputs(d, a):
    """SVG to -o (stdout by default or with -o -); stdout stays free for --json and --map -."""
    stdout = getattr(a, "json", False) or getattr(a, "map", None) == "-"
    if a.out == "-" or not (a.out or a.png or a.pdf or stdout):
        sys.stdout.write(d.svg)
    elif a.out:
        Path(a.out).write_text(d.svg, encoding="utf-8")
    try:
        if getattr(a, "map", None):
            text = json.dumps(d.elements, ensure_ascii=False, indent=1) + "\n"
            if a.map == "-":
                sys.stdout.write(text)
            else:
                Path(a.map).write_text(text, encoding="utf-8")
        if a.png:
            d.png(a.png)
        if a.pdf:
            d.pdf(a.pdf)
    except (RuntimeError, OSError) as e:
        print(f"mgram: {e}", file=sys.stderr)
        return 2
    return 0


def cmd_render(a):
    name = "<stdin>" if a.file == "-" else a.file
    if a.map == "-" and (a.json or a.out == "-"):
        print("mgram: --map - takes stdout; write the SVG with -o FILE and drop --json", file=sys.stderr)
        return 2
    try:
        theme = load(a.theme)
    except MgramError as e:
        print(f"mgram: {e.message}", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8")
        d = render(text, theme, title="diagram" if a.file == "-" else Path(a.file).stem,
                   base=None if a.file == "-" else Path(a.file).parent)
    except MgramError as e:
        if a.json:
            print(json.dumps({"file": name, "error": {"line": e.line, "message": e.message}, "findings": []}))
        else:
            print(f"{name}:{e.line or 1}: error: {e.message}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"mgram: {e}", file=sys.stderr)
        return 2
    if write_outputs(d, a):
        return 2
    if a.json:
        print(json.dumps({"file": name, "error": None, "findings": [f.to_dict() for f in d.findings]},
                         ensure_ascii=False, indent=1))
    else:
        for f in d.findings:
            fix = f"; fix: {f.fix}" if f.fix else ""
            print(f"{name}:{f.line}: {f.check}: {f.message}{fix}", file=sys.stderr)
    return 1 if d.findings else 0


def cmd_freeze(a):
    name = "<stdin>" if a.file == "-" else a.file
    try:
        text = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8")
        out = freeze(text)
        if a.file == "-":
            sys.stdout.write(out)
        elif out != text:
            Path(a.file).write_text(out, encoding="utf-8")
    except MgramError as e:
        print(f"{name}:{e.line or 1}: error: {e.message}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"mgram: {e}", file=sys.stderr)
        return 2
    return 0


QUICKSTART = """\
Quick start
  mgram types                           list diagram types
  mgram help <type>                     syntax, elements, checks and example
  mgram catalog <type> --png cat.png    view symbols and port names
  mgram render FILE --png out.png       render and run readability checks
  mgram freeze FILE                     write placer cells (col/row) into source"""

WORKFLOW = """\
Workflow
  1. Claim: state the one statement the figure must make. A second statement
     is a second diagram.
  2. Type: choose by the question the figure answers (see Diagram types below,
     or run `mgram types`).
  3. Syntax: run `mgram help -v <type>` before the first diagram of a type; it
     prints statements, kinds, options, ports, checks, placer rules, domain
     guidelines and an example. Run `mgram catalog <type> --png /tmp/cat.png`
     (or `-o /tmp/cat.svg` without cairosvg) to inspect symbols and port names.
  4. Source: write the `.mgram` file with the type on line 1, then elements,
     groups and connections. Use `at X,Y` only when `mgram help -v <type>`
     requires it (`hydraulic`); placer types (`col`/`row`) and source-order
     types lay out automatically. Keep labels short (`name | detail`).
  5. Render and check: run `mgram render FILE --png /tmp/out.png` (or
     `-o /tmp/out.svg`). Exit 0 means no finding, 1 means findings
     (`FILE:LINE: check: message; fix: proposal`), 2 means a syntax or usage
     error. Fix each finding at its line and render again. Add
     `allow <check> : <reason>` only when a finding cannot be avoided and
     holds in a review.
  6. Judge the image: open the rendered PNG (or SVG) as a reader who knows
     only the caption. Verify the claim is visible at first glance, no label
     touches a foreign line or frame border, no avoidable bend or crossing
     remains, and text is not crowded. Exit 0 is not enough; adjust hints,
     flags or positions and render again.
  7. Size, freeze and Sphinx: when `size` reports a diagram is too large,
     split it into an overview with `detail=<file>` and detail diagrams before
     picking a larger `size`. Standard Sphinx HTML themes have ~700-800 px
     inner column width (`medium` 720 px fits without scrolling; `large`
     1100 px scrolls unless `mgram_min_scale` is lowered in `conf.py`,
     default 0.9). Run `mgram freeze FILE` to write placer cells (`col`/`row`)
     when the layout must stay stable. In Sphinx, include with
     `.. mgram:: FILE` and `:caption:` (`sphinx-build -W` fails on findings;
     `mgram_ref_resolver` links `ref=` attributes). Keep themes (`--theme`,
     `mgram_theme`) out of the source."""


def type_summary(dtype, verbose=False):
    """Short one-line summary of a diagram type, or its full first sentence when verbose."""
    flat = " ".join(dtype.doc.split())
    sent = re.split(r"(?<!\be\.g)(?<!\bi\.e)\. ", flat, maxsplit=1)[0].rstrip(".")
    return sent if verbose else sent.split(": ", 1)[0]


def format_types(verbose=False, indent=""):
    out = []
    for name, t in diagram_types().items():
        text = type_summary(t, verbose)
        prefix = f"{indent}{name:12} "
        if verbose:
            out.append(textwrap.fill(text, 78, initial_indent=prefix, subsequent_indent=" " * len(prefix)))
        else:
            out.append(prefix + text)
    return out


def cmd_types(a):
    for line in format_types():
        print(line)
    return 0


def describe(dtype, verbose=False):
    """Reference of a diagram type, generated from the registry."""
    out = [dtype.name, "", dtype.doc, "", "Syntax"]
    flags = " ".join(f"[{f}]" for f in dtype.flags)
    sizes = ", ".join(f"{k} {w}x{h}" for k, (w, h) in DEFAULT.sizes.items())
    at = "[at X,Y]" if dtype.placer else "at X,Y"
    grid_syntax = [f"<kind> <id> {at} [options] [: label]",
                   "<kind> <a>[.port] -> <b>[.port] [via X,Y X,Y ...] [options] [: label]",
                   "<group> <id> [options] [: label] {     ... elements ...     }",
                   "text at X,Y : label"]
    out += [f"  {dtype.name} {flags}".rstrip() + "    first line; # starts a comment line"]
    out += ["  " + s for s in (dtype.syntax.splitlines() if dtype.syntax else grid_syntax)]
    out += [f"  size {'|'.join(DEFAULT.sizes)}    maximum px: {sizes}; default medium",
            "  allow <check> : <reason>   accept the findings of one check"]
    if dtype.placer:
        out.append("  align <id> <id> ...   the centres of these elements on one axis along the flow")
    if not dtype.build:
        out.append(f"  Grid units: 1 unit = {DEFAULT.grid:g} px, x to the right, y down; --png scales by 1.5.")
    out += ["  Labels: line 1 | line 2 (\\| for a literal |). A line that starts with | continues the label of the line above.",
            "  Options are key=value or bare flags. Source files end in .mgram."]
    for f, doc in dtype.flags.items():
        out.append(f"  flag {f}: {doc}")
    out += ["", "Options of all elements"] + [f"  {k:8} {v}" for k, v in {**dtype.element_options,
                                                                         **dtype.hint_options, **DETAIL}.items()]
    out.append(f"  ref      also on groups and connections: {REF['ref']}")
    out += ["", "Elements" if dtype.build else "Elements (ports at rot=0)"]
    for k in dtype.elements.values():
        out.append(f"  {k.name}: {k.doc}")
        if k.content:
            out.append("      w, h: minimum size in grid units; the box grows with its content")
        for o, doc in k.options.items():
            out.append(f"      {o}: {doc}")
        if dtype.build:
            continue
        sym = grid.make_symbol(k, {}, 0, DEFAULT.grid)
        ports = []
        for n, p in sym.ports.items():
            bits = [SIDES[(p.nx, p.ny)]] + [x for x in (p.role, p.kind and f"expects {p.kind}",
                                                         p.family and f"{p.family} only",
                                                         "required" if p.need else "") if x]
            ports.append(f"{n} ({', '.join(bits)})")
        if k.auto_ports:
            ports.append("bare id: the side facing the other end, or a neighbouring side that saves a corner; "
                         ".n .e .s .w: that side")
        out.append(f"      ports: {'; '.join(ports) or 'none'}")
        if k.default_port:
            out.append(f"      bare id means port {k.default_port}")
    out += ["", "Connections"]
    for c in dtype.connections.values():
        fams = ", ".join(dtype.families.get(f, f) for f in sorted(c.families))
        out.append(f"  {c.name}: {c.doc}" + (f"; attaches to {fams} ports" if len(dtype.families) > 1 else ""))
        for o, doc in c.options.items():
            out.append(f"      {o}: {doc}")
    if dtype.connection_options:
        out += ["  options of all connections: " + "; ".join(f"{k}: {v}" for k, v in dtype.connection_options.items())]
    if dtype.groups:
        out += ["", "Groups"]
        for g in dtype.groups.values():
            out.append(f"  {g.name}: {g.doc}")
            out += [f"      {o}: {doc}" for o, doc in g.options.items()]
        if dtype.hint_options:
            out += ["  options of all groups"] + [f"      {o}: {doc}" for o, doc in dtype.hint_options.items()]
    out += ["", "Checks (each finding gives exit code 1; 'allow <check> : reason' accepts one)"]
    out += [f"  {k:14} {v}" for k, v in check.check_names(dtype).items()]
    if verbose and dtype.placer:
        sinks = [k.name for k in dtype.elements.values() if k.sink]
        text = (f"Elements of kind {', '.join(sinks)} sit after the elements they exchange lines with, or "
                f"beside the one element of their group they exchange lines with. ") if sinks else ""
        rev = [c.name for c in dtype.connections.values() if c.reverse]
        out += [""] + place_help(text, DEFAULT.grid, dtype.down, rev)
    if verbose and dtype.guide:
        out += ["", "Guidelines"] + ["  " + line if line else "" for line in dtype.guide.splitlines()]
    if dtype.example:
        out += ["", "Example", ""] + ["  " + line for line in dtype.example.splitlines()]
    if not verbose and (dtype.placer or dtype.guide):
        parts = [p for p, on in (("placer rules", dtype.placer), ("domain guidelines", dtype.guide)) if on]
        out += ["", f"Run `mgram help -v {dtype.name}` for {' and '.join(parts)}."]
    return "\n".join(out)


def place_help(sinks, grid, down=False, reverse=()):
    """The placer section, with the sentences on direction, reversed kinds and sinks wrapped into their
    paragraphs."""
    direction = ("The flow runs top to bottom, or left to right with the flag `horizontal`." if down else
                 "The flow runs left to right, or top to bottom with the flag `vertical`.")
    rev = (f" A {' or '.join(reverse)} line counts the other way: b sits before a, so the line points "
           f"back against the flow." if reverse else "")
    text = PLACER_HELP.format(sinks=sinks, grid=f"{grid:g}", direction=direction, reverse=rev)
    out = []
    for para in text.split("\n\n"):
        lines = para.splitlines()
        head = [lines.pop(0)] if not lines[0].startswith("  ") else []
        out += head + textwrap.wrap(" ".join(s.strip() for s in lines), 78, initial_indent="  ",
                                    subsequent_indent="  ") + [""]
    return out[:-1]


def cmd_help(a):
    if not a.type:
        print(WORKFLOW if a.verbose else QUICKSTART)
        print("\nDiagram types")
        for line in format_types(verbose=a.verbose, indent="  "):
            print(line)
        if a.verbose:
            print("\nRun `mgram help -v <type>` for syntax, checks, placer rules and guidelines.")
        else:
            print("\nRun `mgram help <type>` for syntax, or `mgram help -v [type]` for the full guide (AI agents).")
        return 0
    try:
        print(describe(get_type(a.type), verbose=a.verbose))
    except MgramError as e:
        print(f"mgram: {e.message}", file=sys.stderr)
        return 2
    return 0


def cmd_catalog(a):
    try:
        d = catalog(a.type, a.theme)
    except MgramError as e:
        print(f"mgram: {e.message}", file=sys.stderr)
        return 2
    return write_outputs(d, a)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mgram", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="render a diagram and run its checks")
    r.add_argument("file", help="source file (.mgram), - for stdin")
    r.add_argument("--json", action="store_true", help="findings as JSON on stdout")
    r.add_argument("--map", help="element map as JSON: id, refs, kind, bbox of each statement; - for stdout")
    fr = sub.add_parser("freeze", help="write the placer's cells into the source as col and row")
    fr.add_argument("file", help="source file (.mgram), changed in place; - for stdin to stdout")
    sub.add_parser("types", help="list the diagram types")
    h = sub.add_parser("help", help="quick start (no arg) or type reference; add -v for full workflow and guidelines")
    h.add_argument("type", nargs="?", help="diagram type; omit for overview and type list")
    h.add_argument("-v", "--verbose", action="store_true", help="include full workflow, placer rules and domain guidelines")
    c = sub.add_parser("catalog", help="image of all symbols of a type with port names (or its example)")
    c.add_argument("type")
    for p in (r, c):
        p.add_argument("--theme", help="theme file (.toml); default: the default theme")
        p.add_argument("-o", "--out", help="SVG file, - for stdout (default: stdout)")
        p.add_argument("--png", help="PNG file (needs cairosvg)")
        p.add_argument("--pdf", help="PDF file (needs cairosvg)")
    a = ap.parse_args(argv)
    sys.exit({"render": cmd_render, "freeze": cmd_freeze, "types": cmd_types, "help": cmd_help,
              "catalog": cmd_catalog}[a.cmd](a))


if __name__ == "__main__":
    main()
