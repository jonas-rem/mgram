# multigram

multigram renders diagrams from text files. Elements sit on a grid, lines run
orthogonally from port to port, and each render runs readability checks. The
first diagram type is `hydraulic` (hydraulic plans of heat pump systems).

## Quick start

```sh
uv sync
uv run multigram render examples/hydraulic/wp_fbh_tww.mgram > plan.svg
uv run multigram render plan.mgram --png plan.png   # PNG, no SVG
multigram render - < plan.mgram > plan.svg           # source from stdin
uv run multigram help hydraulic      # syntax, kinds, ports, checks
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
- `text at X,Y : label`, `size small|medium|large`,
  `allow <check> : reason`.

Coordinates are grid units (1 unit = 20 px). Labels use `line 1 | line 2`.

## Checks

`multigram render` writes each finding to stderr as
`FILE:LINE: check: message; fix: proposal`. The exit code is 0 without a
finding, 1 with a finding and 2 on a syntax, usage or output error. `--json`
writes the findings to stdout instead. `allow <check> : reason` accepts the
findings of one check for one diagram.

## Python API

```python
import multigram

d = multigram.render(text)          # raises multigram.MultigramError
d.svg, d.svg_inline, d.findings
d.png("plan.png")
```

## Development

`uv run pytest --update-golden` rewrites the golden SVG files in
`tests/golden/`. Review the diff before you commit it.

## License

Apache License 2.0, see `LICENSE`.
