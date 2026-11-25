---
name: multigram
description: Use when drawing, extending or reviewing a diagram as text for technical documentation with multigram (.mgram files): architecture, component and hardware block diagrams, data flow diagrams and threat models, sequence, class and state diagrams, hydraulic plans of heat pump systems. Covers choosing the diagram type, writing the source, fixing the readability findings, judging the PNG and including the diagram in Sphinx.
---

# Diagrams with multigram

multigram renders `.mgram` text files to SVG, PNG and PDF and runs
readability checks on each render. The tool is the syntax reference: this
skill holds only the workflow. In a uv project that depends on multigram,
run it as `uv run multigram`; elsewhere as
`uv run --project <multigram checkout> multigram`. Write PNGs to a temporary
directory; generated images do not go into the repository.

## Workflow

1. **Claim.** Write down the one statement the figure must make, for example
   "the gateway is the only path from the sensor node to the cloud". One
   statement per diagram; a second statement is a second diagram.
2. **Type.** `multigram types` lists the types. Choose by the question the
   figure answers: structure of parts (`component`), hardware of a device,
   ICs, buses and power rails (`block`), data and trust (`dfd`), order of
   messages (`sequence`), people and devices across trust zones
   (`ceremony`), types in code (`class`), states of one object (`state`),
   durations and timing on a time axis, or a schedule (`gantt`), fields of
   a packet header, record or register (`packet`), execution contexts and
   where code may block (`layers`), pipes of a heating system
   (`hydraulic`). The page "Choose a diagram type" of the showcase
   (`docs/choose.rst`) compares them.
3. **Syntax.** `multigram help <type>` prints the statements, kinds,
   options, ports, checks and an example. Read it before the first diagram
   of a type. `multigram catalog <type> --png /tmp/cat.png` draws each
   symbol; view it. For `hydraulic` read `hydraulic.md`, for `dfd` read
   `dfd.md` next to this file.
4. **Source.** Write the `.mgram` file: first line the type, then elements,
   groups, then connections. Types with a placer (`help` lists `col` and
   `row`) need no `at`: let the placer lay out and add a `col=` or `row=`
   hint only when the picture needs it. `hydraulic` needs `at X,Y` on each
   element. Keep labels short: name in line 1, function in line 2
   (`a | b`).
5. **Render.** `multigram render FILE --png /tmp/out.png`. Exit code 0 means
   no finding, 1 findings, 2 a syntax or usage error. Each finding is
   `FILE:LINE: check: message; fix: proposal`; fix each one at that line and
   render again. Add `allow <check> : <reason>` only when the finding cannot
   be avoided and the reason holds in a review.
6. **Look.** Open the PNG and judge it as a reader who knows only the
   caption:
   - the claim is visible at first glance;
   - no label sits on or touches a foreign line or a frame border;
   - no bend or crossing that another position would avoid;
   - text is readable at the size setting, nothing is crowded.
   Change hints, positions or the flags of the first line (`help` lists
   them, for example `horizontal`) and repeat from step 5. No finding is
   not enough; the PNG decides.
7. **Too large.** The `size` check reports a diagram larger than its size
   setting (`size small|medium|large|tall`). Split it: an overview diagram
   whose elements carry `detail=<file>` and one detail diagram per element.
   Choose a larger `size` only when the page has room for it.
8. **Sphinx.** Include the file with the directive and a caption that states
   the claim:

   ```rst
   .. multigram:: diagrams/gateway.mgram
      :caption: The gateway is the only path from the sensor to the cloud.
   ```

   Findings become Sphinx warnings, so `sphinx-build -W` fails on them.
   To link elements to requirements or API docs, give them `ref=A,B` and
   set `multigram_ref_resolver` in `conf.py`, a callable
   `(app, fromdocname, ref) -> URL or None`.
9. **Freeze.** When the layout must stay stable while the source grows,
   `multigram freeze FILE` writes the placer's `col` and `row` on each
   element and group. Then change single values.

The theme (`--theme theme.toml`, `multigram_theme` in `conf.py`) is presentation;
never put it into the source.
