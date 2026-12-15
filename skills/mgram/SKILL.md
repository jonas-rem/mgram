---
name: mgram
description: Use when drawing, extending or reviewing technical diagrams as text with mgram (.mgram files): architecture, component, hardware block, execution layers, architecture stacks, class, sequence, state, linear statechart notation (lsm), Gantt and timing, packet and register layouts, data flow diagrams and threat models, security ceremonies, and hydraulic plans.
---

# Diagrams with mgram

`mgram` is self-documenting: the CLI holds the workflow, syntax, checks,
domain guidelines and examples for every diagram type. Run `mgram` directly
(or `uv run mgram` in a uv project that depends on it).

1. Run `mgram help -v` once for the diagram workflow and list of types.
2. Run `mgram help -v <type>` before writing the first diagram of a type. Run
   `mgram catalog <type> --png /tmp/cat.png` (or `-o /tmp/cat.svg` without
   cairosvg) when you need to see its symbols and port names.
3. Write the `.mgram` source and render it with
   `mgram render FILE --png /tmp/out.png` (or `-o /tmp/out.svg`). Write
   preview images to a temporary directory; never commit generated images.
4. Fix each finding reported by `mgram render` at its source line until the
   exit code is 0. Use `allow <check> : <reason>` only when a finding cannot
   be avoided and the reason holds in a review.
5. Open the rendered PNG and judge it as a reader who knows only the
   caption. Exit code 0 is not enough: refine layout hints, flags or
   positions and render again until the claim is clear at first glance and
   no label, line or frame is crowded.
