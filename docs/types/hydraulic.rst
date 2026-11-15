Hydraulic plans
===============

A hydraulic plan (German: Hydraulikschema) shows how the pipes of a heating
system connect heat pump, storage tanks, valves, pumps and heating circuits,
and which sensors and electric lines the controller uses. The symbols
follow German practice; the examples have English labels.

When to use it
--------------

Use a hydraulic plan when the reader must follow the water: which pipe
supplies which circuit, where a valve switches, in which direction the water
flows. The checks know the pipe kinds, so they report a return pipe on a
supply port, a pipe against the flow direction of a port and a tee that
joins different pipe kinds.

Use another type when:

- the diagram shows data or software, not water: use a :doc:`dfd`;
- the reader needs dimensions or the position of parts in a building: a
  hydraulic plan is not to scale.

The type has no placer: each element needs ``at X,Y``. Positions are part of
the message of a plan (supply at the top, return at the bottom, flow from
left to right), so an automatic layout does not help here.

Examples
--------

The sources are in ``examples/hydraulic/`` of the repository.

**Low complexity:** heat pump and underfloor heating, ``size small``
(360 × 300 px).

.. multigram:: ../../examples/hydraulic/wp_fbh.mgram
   :caption: The heat pump supplies the underfloor heating directly.

**Medium complexity:** a switching valve between underfloor heating and a
hygiene tank for drinking water, with sensors and electric lines,
``size medium`` (720 × 540 px).

.. multigram:: ../../examples/hydraulic/wp_fbh_tww.mgram
   :caption: The switching valve supplies the underfloor heating over port A
             and the hygiene tank over port B.

**With groups:** ``area`` frames show the rooms. The frames make the plan
wider, and lines cross the frame borders.

.. multigram:: ../../examples/hydraulic/wp_areas.mgram
   :caption: The heat pump stands outside; valve and tank are in the boiler
             room.

**High complexity:** two plans of one system, as built and as planned. The
existing system with two switching valves and a heating pump needs
``size large`` (1100 × 720 px); the plan of the change fits ``medium``.

.. multigram:: ../../examples/hydraulic/vorher.mgram
   :caption: As built: the combination tank separates heat pump and heating
             circuit.

.. multigram:: ../../examples/hydraulic/nachher.mgram
   :caption: As planned: the underfloor heating is connected directly to the
             heat pump.

Symbols
-------

.. multigram-catalog:: hydraulic
   :caption: All element kinds with their port names.

Complexity
----------

- ``size medium`` holds about 12 to 15 elements with their labels, for
  example one heat pump, one tank, one valve, one heating circuit, sensors
  and connection points. A second switching valve or a second heating circuit
  can need ``large``.
- Each electric line (``el``) to the controller needs its own route around
  the pipes. With more than about four of them, crossings add up; consider a
  separate plan of the control wiring.
- Split a plan when it shows two systems that only share one pipe pair, for
  example a heat pump circuit and a solar circuit. Each plan then shows the
  shared pipes as connection points (``conn``).
- A label beside a symbol needs room. When ``label-overlap`` or ``spacing``
  reports a finding, move the element by whole grid units or select another
  label side (``label=``), not a smaller label.

Typical mistakes:

- A junction without a ``tee``: two pipes that meet on a port. The ``port``
  and ``junction`` checks report it.
- A pipe written against the flow: write each pipe from the outlet to the
  inlet, so that ``flow`` arrows point the right way.
- ``via`` points on a line that passes close to another pipe: the
  ``on-top`` and ``spacing`` checks report it; keep at least half a grid
  unit between parallel pipes.
