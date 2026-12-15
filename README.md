# mgram

[![PyPI](https://img.shields.io/pypi/v/mgram)](https://pypi.org/project/mgram/)

mgram is a diagramming tool for technical diagrams, built for agentic use and
docs-as-text. Diagrams are written in plain text (`.mgram`), exported to SVG,
PNG or PDF, or embedded directly in Sphinx documentation.

See the full showcase and documentation at
[jonas-rem.github.io/mgram](https://jonas-rem.github.io/mgram/).

## Example

```text
sequence
size small
participant node : Sensor node
participant gw : Gateway
participant cloud : Cloud
call node -> node : sample SHT40
send node -> gw : notify reading
call gw -> cloud : publish QoS 1
call cloud -> cloud : store
reply cloud -> gw : PUBACK
```

![Sequence diagram of a sensor measurement upload](https://raw.githubusercontent.com/jonas-rem/mgram/main/docs/showcase/sequence-measurement_upload.png)

## Showcase

**Data flow diagram (`dfd`)** ([source](https://github.com/jonas-rem/mgram/blob/main/examples/dfd/sensor_to_cloud.mgram),
[docs](https://jonas-rem.github.io/mgram/types/dfd.html)):

![Data flow diagram of a sensor-to-cloud system](https://raw.githubusercontent.com/jonas-rem/mgram/main/docs/showcase/dfd-sensor_to_cloud.png)

**Timing and Gantt chart (`gantt`)** ([source](https://github.com/jonas-rem/mgram/blob/main/examples/gantt/duty_cycle.mgram),
[docs](https://jonas-rem.github.io/mgram/types/gantt.html)):

![Duty cycle timing diagram](https://raw.githubusercontent.com/jonas-rem/mgram/main/docs/showcase/gantt-duty_cycle.png)

**Packet layout (`packet`)** ([source](https://github.com/jonas-rem/mgram/blob/main/examples/packet/tcp.mgram),
[docs](https://jonas-rem.github.io/mgram/types/packet.html)):

![TCP header packet diagram](https://raw.githubusercontent.com/jonas-rem/mgram/main/docs/showcase/packet-tcp.png)

**Hydraulic plan (`hydraulic`)** ([source](https://github.com/jonas-rem/mgram/blob/main/examples/hydraulic/wp_fbh_tww.mgram),
[docs](https://jonas-rem.github.io/mgram/types/hydraulic.html)):

![Heat pump hydraulic plan](https://raw.githubusercontent.com/jonas-rem/mgram/main/docs/showcase/hydraulic-wp_fbh_tww.png)

## Diagram types

mgram supports 13 diagram types (see the
[diagram selection guide](https://jonas-rem.github.io/mgram/choose.html)):

| Type | Purpose |
|---|---|
| [`component`](https://jonas-rem.github.io/mgram/types/component.html) | UML component and architecture block diagrams |
| [`block`](https://jonas-rem.github.io/mgram/types/block.html) | Hardware block diagrams with buses, signals and power trees |
| [`layers`](https://jonas-rem.github.io/mgram/types/layers.html) | Execution contexts, layers and seams |
| [`stack`](https://jonas-rem.github.io/mgram/types/stack.html) | Architecture stack diagrams with nested groups, rows and cross-cutting bands |
| [`class`](https://jonas-rem.github.io/mgram/types/class.html) | UML class diagrams with attributes and operations |
| [`sequence`](https://jonas-rem.github.io/mgram/types/sequence.html) | UML sequence diagrams |
| [`state`](https://jonas-rem.github.io/mgram/types/state.html) | UML statecharts with composite states |
| [`lsm`](https://jonas-rem.github.io/mgram/types/lsm.html) | Linear statecharts (Samek) for hierarchical state machines |
| [`gantt`](https://jonas-rem.github.io/mgram/types/gantt.html) | Gantt charts and timing diagrams |
| [`packet`](https://jonas-rem.github.io/mgram/types/packet.html) | Bit-level packet headers and register layouts |
| [`dfd`](https://jonas-rem.github.io/mgram/types/dfd.html) | Data flow diagrams for threat modelling |
| [`ceremony`](https://jonas-rem.github.io/mgram/types/ceremony.html) | Security ceremonies across trust zones |
| [`hydraulic`](https://jonas-rem.github.io/mgram/types/hydraulic.html) | Hydraulic plans of heat pump systems |

## Quick start

```sh
pip install 'mgram[png,sphinx]'   # extras: png (cairosvg + libcairo), sphinx
```

Render a diagram or inspect the syntax of a type:

```sh
mgram render examples/dfd/sensor_to_cloud.mgram > diagram.svg
mgram render examples/dfd/sensor_to_cloud.mgram --theme docs/theme.toml --png diagram.png
mgram help                        # quick start and diagram types
mgram help dfd                    # syntax, kinds, ports, checks and example
mgram help -v dfd                 # include placer rules and domain guidelines
mgram catalog hydraulic > catalog.svg
```

Exit codes of `mgram render`: `0` without findings, `1` with findings (printed
to stderr as `FILE:LINE: check: message; fix: proposal`), and `2` on a syntax,
usage or output error.

## Documentation and integrations

The [usage guide](https://jonas-rem.github.io/mgram/usage.html) covers:

- **Syntax and auto-layout:** grid coordinates, placer hints (`col`, `row`,
  `align`), `mgram freeze` and detail links (`detail=`).
- **Python API:** `mgram.render()` and `mgram.freeze()` with element bounding
  boxes and references (`ref=`).
- **Sphinx extension:** `.. mgram::` and `.. mgram-catalog::` directives with
  inline SVG HTML, PDF LaTeX output and reference resolvers.
- **Themes:** TOML theme files for colours, accent tinting, fonts and CSS.
- **AI coding agents:** `mgram help -v` and `mgram help -v <type>` teach the
  workflow, syntax, checks and domain guidelines directly from the CLI;
  [`skills/mgram/`](https://github.com/jonas-rem/mgram/tree/main/skills/mgram) is an optional thin skill wrapper.

## Contributing

See [CONTRIBUTING.md](https://github.com/jonas-rem/mgram/blob/main/CONTRIBUTING.md) and the
[development guide](https://jonas-rem.github.io/mgram/development.html).

## License

Apache License 2.0, see [LICENSE](https://github.com/jonas-rem/mgram/blob/main/LICENSE).
