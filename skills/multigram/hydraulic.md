# Hydraulic plans

Domain rules for the type `hydraulic`. `multigram help hydraulic` gives the
kinds, ports and options; `multigram catalog hydraulic --png /tmp/cat.png`
shows the symbols with their port names.

## Before the source

- Collect the system: heat source, storage, consumers (heating circuits,
  domestic hot water), pumps, valves, sensors. Ask for what is missing
  instead of inventing parts; name open points in a label or report them.
- Sketch the layout on the grid (1 unit = 20 px) before writing
  coordinates. Write all elements first, then the pipes in flow direction,
  then the `el` lines.

## Layout

- Flow left to right: heat source left, distribution (pump, valve) in the
  middle, consumers right, tanks below the distribution.
- Flow on top, return below; one horizontal pipe per circuit at the
  height of its ports. Place elements so that connected ports share an x or
  a y; then the pipes are straight.
- `heatpump`, `ufh` and `buffer` with the same `h` have their ports at the
  same heights.
- The `heatpump` contains the controller and the charging pump: no `pump` in
  its flow, no separate controller. `el` lines end on the heat pump box
  (`el t1 -> wp`). Route them with `via` above the plan and let them enter
  from the top at different x (at least 0.5 units apart), never next to the
  `vl` and `rl` ports. `el` lines never run on top of each other.
- Domestic hot water: `hygiene` (drinking water in the coil) or `combi`.
- `combi`: upper 2/3 hot-water zone, lower 1/3 heating water, separated only
  by stratification. Hot-water loading: `ww_vl` in, `ww_rl` back to the heat
  pump. Heating loading: `hz_vl` in, `rl` back; join `ww_rl` and `rl` with a
  `tee`. The heating circuit takes `hk_vl` and returns into `hk_rl`. One
  sensor per zone on the east wall. Example:
  `examples/hydraulic/wp_kombispeicher.mgram`.
- Circulation at `hygiene` or `combi`: option `zirk`; the `zirk` pipe with
  its pump enters port `zirk`.
- `expansion`: on a `tee` in the return before the heat pump
  (`rl mag.p -> j1`); below the pipe with `rot=180`.
- `separator`: inline in the return before the heat pump, between the last
  tee and `wp.rl`. For flow east to west use `mirror`, not `rot=180`, so the
  sludge pocket points down.
- `sensor`: `at` is the contact point on the pipe or tank wall, `side`
  points to the free side. Outdoor sensor: `stem=0 text=TO`.
- Junctions only with `tee`; a tee joins pipes of one kind.
- Rooms or sites (boiler room, outdoors): group the elements with `area`.
- Labels: ID in line 1 (`P1`, `T1`, `DV`), function in line 2. Use the
  same IDs in a parts list. Add the flag `legend` to the first line when the
  reader needs the pipe colours.

## Hydraulic checklist

- Each circuit is closed: from the heat source over `vl` through the
  consumer and back over `rl`.
- Each pump sits in a pipe and points in the flow direction (`in` to `out`).
- `valve3`: `ab` from the source, `a` and `b` to the consumers; the label
  says which way serves what; `closed=a|b` marks the way that is closed
  without power, if known. In a return, `merge`: `a` and `b` from the
  consumers, `ab` back to the source.
- Sensors where the controller needs them: flow after the heat source,
  return, tank, outdoor.
- Each pump, valve and sensor outside the heat pump has an `el` line to the
  heat pump, unless the user says otherwise.
- Drinking water (`kw`, `ww`, `zirk`) never connects to heating water (`vl`,
  `rl`) except through the coil of `hygiene` or `combi`.
- Not drawable yet (report as missing if relevant): safety valve, check
  valve, shut-off valves, mixer, immersion heater, brine circuit. Ask before
  adding a plain element for them.

## Language

Labels in the language of the document, short, one term per concept: flow,
return, diverter valve, hygiene tank, underfloor heating (German: Vorlauf,
Rücklauf, Umschaltventil, Hygienespeicher, Fußbodenheizung). The legend
texts are English and fixed: Heating flow, Heating return, Cold drinking
water (PWC), Hot drinking water (PWH), Circulation (PWH-C), Electrical line;
leave out the flag `legend` on a page in another language. The caption is
one sentence: the claim of the plan.
