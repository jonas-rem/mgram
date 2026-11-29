# mgram

mgram renders diagrams from text files. Elements sit on a grid, lines run
orthogonally from port to port, and each render runs readability checks. The
diagram types are:

- `hydraulic`: hydraulic plans of heat pump systems;
- `dfd`: data flow diagrams for threat modelling;
- `sequence`: UML sequence diagrams, laid out in source order without a grid;
- `ceremony`: security ceremonies, people and devices as lanes in trust zones
  that exchange messages, laid out as a sequence diagram;
- `class`: UML class diagrams with attributes and operations;
- `component`: UML component diagrams and block diagrams of an architecture;
- `block`: hardware block diagrams, ICs in packages and on boards, joined by
  buses, signals and a power tree;
- `state`: UML state machine diagrams with composite states;
- `gantt`: Gantt charts and timing diagrams on a time axis of dates or of
  a unit such as ms, laid out in source order without a grid;
- `packet`: packet headers, records and register layouts with fields of a
  width in bits, wrapped into rows, laid out in source order without a grid;
- `layers`: layer diagrams of execution contexts, their parts and the seams
  between them, laid out in source order without a grid.

## Quick start

```sh
uv sync
uv run mgram render examples/hydraulic/wp_fbh_tww.mgram > plan.svg
uv run mgram render plan.mgram --png plan.png   # PNG, no SVG
uv run mgram render plan.mgram --theme theme.toml --png plan.png
uv run mgram render - < plan.mgram > plan.svg    # source from stdin
uv run mgram help hydraulic      # syntax, kinds, ports, checks
uv run mgram freeze - < examples/dfd/sensor_context.mgram  # placer cells as col/row
uv run mgram catalog hydraulic --png catalog.png
uv run pytest
```

Source files end in `.mgram`. `render` and `catalog` write the SVG to stdout
unless `-o`, `--png`, `--pdf`, `--json` or `--map -` is given, and print
nothing else on success. `render --map FILE` writes the element map as JSON.
PNG and PDF output need the extra `png` (cairosvg and libcairo).

## A diagram in text

```text
hydraulic legend
heatpump wp at 3,8 h=6 : HP1 | Air-to-water heat pump
ufh fbh at 14,8 h=6 : UFH | Underfloor heating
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

Coordinates are grid units (1 unit = 20 px). Labels use `line 1 | line 2`
(`\|` for a literal `|`); a line that starts with `|` continues the label
of the line above, for example one class member per line.
Each element takes `detail=<file>`: the file of a detail diagram, relative to
the source file. The element gets a marker, and a check reports a missing file.
Each element, group and connection takes `ref=A,B`: references, not drawn.
The SVG marks what a statement draws with `data-id` and `data-refs`, and
Sphinx links it with `mgram_ref_resolver`; `docs/usage.rst` describes
the element references.

## Placer, hints and freeze

A diagram type with a placer (`dfd`, `class`, `component`, `block`, `state`)
accepts a source without any `at`. The placer puts the elements in columns
along the flow, left to right (`dfd`) or top to bottom (the UML types and
`block`); the flag `vertical` or `horizontal` changes the direction. It
keeps the members of a group together and leaves room for the labels; the
router then finds a path for each line. A connection that names a bare id
attaches to the side of the element that faces the other end; several
connections on one side spread along it. An end moves along its side, or to
a neighbouring side if the source names none, where that saves the line a
corner.

Each element and each group sits in a cell of its block (the diagram or the
group around it). `col=N` and `row=N` replace the column and the order across
the flow that the placer would compute; it computes the rest, including all
gaps and routes. `align a b c` puts the centres of these elements on one
axis along the flow, so that the lines between them run straight through
the middle. `mgram help dfd` explains the rules.

`mgram freeze FILE` writes `col` and `row` on each element and group and
leaves all other text as it is; the render stays the same. Then change single
values. `mgram freeze -` reads stdin and writes stdout. `at X,Y` on each
element is the manual mode, and `via` fixes a route by hand.

## Checks

`mgram render` writes each finding to stderr as
`FILE:LINE: check: message; fix: proposal`. The exit code is 0 without a
finding, 1 with a finding and 2 on a syntax, usage or output error. `--json`
writes the findings to stdout instead. `allow <check> : reason` accepts the
findings of one check for one diagram.

## Python API

```python
import mgram

d = mgram.render(text, base=".", size="large")  # size replaces the source; raises MgramError
d.svg, d.svg_inline, d.findings
d.elements                          # [{id, refs, kind, bbox: [x, y, w, h]}], connections add points
d.png("plan.png")
mgram.freeze(text)              # source with the placer's cells
```

## Sphinx

Add `"mgram.sphinx"` to `extensions` in `conf.py`, then include a diagram
with `.. mgram:: path/to/file.mgram` and the symbols of a type with
`.. mgram-catalog:: dfd`. `docs/usage.rst` lists the options.

## Themes

The default theme is the only built-in one. A theme file in TOML changes its
colours, fonts, font sizes or the CSS of a style class. `accent` replaces the
greys (box fill, frames, secondary text) with tints of one colour; text and
main lines stay dark:

```toml
[palette]
accent = "#3A6EA5"
boundary = "#FF8A80"
highlight = "#DF8F3A"
```

The flag `highlight` on an element (`process boot highlight : Bootloader`)
draws it with a `highlight` outline and a `highlight-fill` fill, by default
orange on light orange, the complement of the blue accent of the showcase.
It marks the element under analysis or the main state. Without
`highlight-fill`, mgram mixes it from `highlight` and `bg`.

Select the file with `--theme FILE` on `render` and `catalog`, with
`mgram.render(text, theme=...)`, or with `mgram_theme` in `conf.py`.
The source of a diagram never names a theme. `docs/usage.rst` describes the
format.

## Agent skill

`skills/mgram/` is a skill for AI coding agents such as Claude Code. It
holds the workflow (choose the type, write the source, fix each finding,
judge the PNG, include it in Sphinx) and the domain rules of some types; the
syntax comes from `mgram help <type>`. Install it for one project or for
all projects:

```sh
ln -s "$PWD/skills/mgram" /path/to/project/.claude/skills/mgram
ln -s "$PWD/skills/mgram" ~/.claude/skills/mgram
```

A copy works as well, but does not follow updates.

## Moving from hplan

mgram replaces `hplan` from `techdoc_hydraulic`. The source of a plan
stays the same: the first line `hydraulic [legend]`, the element kinds,
ports, options, pipe kinds and `via` are the same. Only the integration
changes:

| hplan | mgram |
|---|---|
| file `plan.hyd` | `plan.mgram`; other extensions work too |
| `hplan plan.hyd` writes `plan.svg` | `mgram render plan.hyd -o plan.svg` |
| `hplan plan.hyd --png p.png` | `mgram render plan.hyd --png p.png` |
| `hplan --catalog` | `mgram catalog hydraulic` |
| exit code 1 on an error | 2 on an error, 1 on findings |
| `extensions = ["hplan.sphinx"]` | `extensions = ["mgram.sphinx"]` |
| `hplan_palette = {"vl": "#D00000"}` | a theme file with `[palette]`, set as `mgram_theme` |
| `.. hydraulic:: plan.hyd` | `.. mgram:: plan.mgram` |
| `.. hydraulic-catalog::` | `.. mgram-catalog:: hydraulic` |
| `:caption:`, `:name:` | the same |
| `:height:`, `:columns:` | not supported; remove them |

The conversion of a Sphinx project is mechanical:

```sh
for f in *.hyd; do git mv "$f" "${f%.hyd}.mgram"; done
sed -i -e 's/^\.\. hydraulic::/.. mgram::/' \
    -e 's/^\.\. hydraulic-catalog::/.. mgram-catalog:: hydraulic/' \
    -e '/^   :height:/d' -e '/^   :columns:/d' -e 's/\.hyd$/.mgram/' *.rst
sed -i 's/"hplan\.sphinx"/"mgram.sphinx"/' conf.py
```

mgram runs more checks than hplan, for example `size` and
`label-overlap` against element outlines, so a plan that hplan accepts can
give findings; fix them in the source. Differences in the output:

- The legend texts and the letters `HP` in the heat pump are English; hplan
  writes German (`Heizung Vorlauf`, `WP`). Leave out the flag `legend` on a
  German page.
- In a PDF, a figure has its natural size, scaled down to the text width;
  hplan scales it to `:height:` (a fraction of the text height), which keeps
  a plan and a parts list on one A4 page.
- The frame and caption style of `hplan.css` is not part of the extension.
- A title block and a parts list stay plain `list-table` directives, as in
  hplan.

## Development

`make` lists the targets:

| Command | Effect |
|---|---|
| `make test` | run the tests; they also build the showcase |
| `make lint` | run the linter (`ruff`) |
| `make golden` | rewrite the golden SVG files in `tests/golden/` |
| `make html` | build the showcase to `docs/_build/html` |
| `make pdf` | build the showcase as PDF to `docs/_build/latex`; needs LaTeX (`latexmk`) |
| `make docs` | serve the showcase on `http://localhost:8000` and rebuild it on a change in `docs/`, `examples/` or `src/` |
| `make png` | render each example to `_build/examples/` as PNG |
| `make clean` | remove the build output |

Review the diff of the golden files before you commit it. The showcase in
`docs/` shows each diagram type and helps select one.

`tests/test_properties.py` renders random diagrams of each type with a placer
and asserts invariants: no exception, orthogonal lines that end on their
elements, a finding for each overlap or line through an element, and an
unchanged render after `freeze`. A failure prints the source and the command
that repeats it, such as `pytest tests/test_properties.py --fuzz 18 -k dfd-17`;
`--fuzz 1000` runs 1000 seeds per type instead of 6. The tests run on all
cores (`pytest-xdist`, `-n auto`); `-n 0` runs them in one process, which is
faster for a single case.

`.pre-commit-config.yaml` runs `ruff`, `uv lock --check` and `pytest` as
pre-commit hooks; enable them with `pre-commit install` (or
`uvx pre-commit install`).

The CI workflow in `.github/workflows/ci.yml` lints the code, runs the tests on
Python 3.11 and 3.14 and builds the showcase with `-W`, so a Sphinx warning
fails the build. Each push to `main` publishes the showcase on GitHub Pages.
Before the first deployment, set Settings → Pages → Source to "GitHub Actions"
in the repository.

## License

Apache License 2.0, see `LICENSE`.
