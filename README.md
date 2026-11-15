# multigram

multigram renders diagrams from text files. Elements sit on a grid, lines run
orthogonally from port to port, and each render runs readability checks. The
diagram types are:

- `hydraulic`: hydraulic plans of heat pump systems;
- `dfd`: data flow diagrams for threat modelling;
- `sequence`: UML sequence diagrams, laid out in source order without a grid;
- `class`: UML class diagrams with attributes and operations;
- `component`: UML component diagrams and block diagrams of an architecture;
- `state`: UML state machine diagrams with composite states.

## Quick start

```sh
uv sync
uv run multigram render examples/hydraulic/wp_fbh_tww.mgram > plan.svg
uv run multigram render plan.mgram --png plan.png   # PNG, no SVG
uv run multigram render plan.mgram --theme dark --png plan.png
multigram render - < plan.mgram > plan.svg           # source from stdin
uv run multigram help hydraulic      # syntax, kinds, ports, checks
uv run multigram freeze - < examples/dfd/sensor_context.mgram  # placer cells as col/row
uv run multigram catalog hydraulic --png catalog.png
uv run pytest
```

Source files end in `.mgram`. `render` and `catalog` write the SVG to stdout
unless `-o`, `--png`, `--pdf` or `--json` is given, and print nothing else on
success. PNG and PDF output need the extra `png` (cairosvg and libcairo).

## A diagram in text

```text
hydraulic legend
heatpump wp at 3,8 h=6 : WP1 | Luft/Wasser-Wärmepumpe
ufh fbh at 14,8 h=6 : FBH | Fußbodenheizung
vl wp.vl -> fbh.vl flow
rl fbh.rl -> wp.rl
```

The first line names the diagram type and its flags. The statements are:

- `<kind> <id> at X,Y [options] [: label]`: an element;
- `<kind> <a>[.port] -> <b>[.port] [via X,Y ...] [options] [: label]`: a
  connection;
- `<kind> <id> [options] [: label] {` ... `}`: a group with a frame;
- `text at X,Y : label`, `size small|medium|large|tall`,
  `allow <check> : reason`.

Coordinates are grid units (1 unit = 20 px). Labels use `line 1 | line 2`; a
line that starts with `|` continues the label of the line above, for example
one class member per line.
Each element takes `detail=<file>`: the file of a detail diagram, relative to
the source file. The element gets a marker, and a check reports a missing file.

## Placer, hints and freeze

A diagram type with a placer (`dfd`, `class`, `component`, `state`) accepts
a source without any `at`. The placer puts the elements in columns along the
flow, left to right (`dfd`) or top to bottom (the UML types); the flag
`vertical` or `horizontal` changes the direction. It keeps the members of a
group together and leaves room for the labels; the router then finds a path for each line. A
connection that names a bare id attaches to the side of the element that
faces the other end; several connections on one side spread along it.

Each element and each group sits in a cell of its block (the diagram or the
group around it). `col=N` and `row=N` replace the column and the order across
the flow that the placer would compute; it computes the rest, including all
gaps and routes. `multigram help dfd` explains the rules.

`multigram freeze FILE` writes `col` and `row` on each element and group and
leaves all other text as it is; the render stays the same. Then change single
values. `multigram freeze -` reads stdin and writes stdout. `at X,Y` on each
element is the manual mode, and `via` fixes a route by hand.

## Checks

`multigram render` writes each finding to stderr as
`FILE:LINE: check: message; fix: proposal`. The exit code is 0 without a
finding, 1 with a finding and 2 on a syntax, usage or output error. `--json`
writes the findings to stdout instead. `allow <check> : reason` accepts the
findings of one check for one diagram.

## Python API

```python
import multigram

d = multigram.render(text, base=".")  # raises multigram.MultigramError
d.svg, d.svg_inline, d.findings
d.png("plan.png")
multigram.freeze(text)              # source with the placer's cells
```

## Sphinx

Add `"multigram.sphinx"` to `extensions` in `conf.py`, then include a diagram
with `.. multigram:: path/to/file.mgram` and the symbols of a type with
`.. multigram-catalog:: dfd`. `docs/usage.rst` lists the options.

## Themes

The built-in themes are `default` and `dark`. A theme file in TOML extends
one of them and changes colours, fonts, font sizes or the CSS of a style
class:

```toml
extends = "dark"
[palette]
boundary = "#FF8A80"
```

Set the theme with `--theme NAME|FILE` on `render` and `catalog`, with
`multigram.render(text, theme=...)`, or with `multigram_theme` in `conf.py`.
The source of a diagram never names a theme. `docs/usage.rst` describes the
format.

## Agent skill

`skills/multigram/` is a skill for AI coding agents such as Claude Code. It
holds the workflow (choose the type, write the source, fix each finding,
judge the PNG, include it in Sphinx) and the domain rules of some types; the
syntax comes from `multigram help <type>`. Install it for one project or for
all projects:

```sh
ln -s "$PWD/skills/multigram" /path/to/project/.claude/skills/multigram
ln -s "$PWD/skills/multigram" ~/.claude/skills/multigram
```

A copy works as well, but does not follow updates.

## Development

`make` lists the targets:

| Command | Effect |
|---|---|
| `make test` | run the tests; they also build the showcase |
| `make golden` | rewrite the golden SVG files in `tests/golden/` |
| `make html` | build the showcase to `docs/_build/html` |
| `make docs` | serve the showcase on `http://localhost:8000` and rebuild it on a change in `docs/`, `examples/` or `src/` |
| `make png` | render each example to `_build/examples/` as PNG |
| `make clean` | remove the build output |

Review the diff of the golden files before you commit it. The showcase in
`docs/` shows each diagram type and helps select one.

## License

Apache License 2.0, see `LICENSE`.
