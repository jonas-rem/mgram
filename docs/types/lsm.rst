Linear statecharts
==================

A linear statechart (``lsm``) draws a hierarchical state machine as a
top-to-bottom outline of indented rows, without two-dimensional box placement.
Each state is a row with a horizontal rail, nesting is shown by indentation
and vertical nesting guides, and transitions run right into automatic vertical
lanes that end on their target state's rail.

The notation is based on Miro Samek's `Linear Statechart Notation
<https://doi.org/10.5281/zenodo.24519411>`_ (see also the `interactive
demonstration <https://www.state-machine.com/ai-statechart>`_ and the
`original 2010 article
<https://www.state-machine.com/linear-statechart-notation/>`_).

When to use it
--------------

Use ``lsm`` when a hierarchical state machine has several nesting levels,
inherited superstate transitions, history pseudostates (shallow ``H`` or deep
``H*``), internal transitions or nested guarded choices. Because every state
lists its entry and exit actions, initial and history transitions, and event
handlers directly beneath its name, a reader can see what a state handles
without scanning four sides of nested boxes.

Use another type when:

- the machine is small (up to about ten states) and its two-dimensional shape
  shows a cycle or main path at a glance: use :doc:`state`;
- the messages between several participants matter more than the state of
  one: use :doc:`sequence`;
- durations on a time axis matter more than events: use :doc:`gantt`.

The layout is deterministic and follows the source order of sibling states and
transitions. Within each state, rows appear in fixed order: ``entry``,
``exit``, ``initial``, ``history``, transitions (``on``) and substates.
Transitions to the same target state share one vertical lane with junction
dots; pass the flag ``separate`` on the first line to give each transition its
own lane. Add ``fold`` to a composite state or choice to collapse its contents
onto one row (``...``) and redirect incoming transitions onto the folded
state's rail. Add ``highlight`` to emphasise a state (and its transitions) or
a single transition.

Examples
--------

The sources are in ``examples/lsm/`` of the repository. The first three
examples show the same climate-sensor statecharts as :doc:`state` so both
notations can be compared directly. For small machines (``duty_cycle`` and
``ble_connection``), two-dimensional :doc:`state` shows the cycle at a glance;
``lsm`` pays off once nesting and error paths grow, as in ``ota_update`` and
``sensor_modes``.

**Low complexity (duty cycle):** the measurement duty cycle with a guarded
choice, matching ``examples/state/duty_cycle.mgram``.

.. mgram:: ../../examples/lsm/duty_cycle.mgram
   :caption: The sensor node sleeps, measures and stores a record only when
             the value has changed.

**Composite state (BLE connection):** the BLE (Bluetooth Low Energy)
connection with a composite ``Connected`` state, a self-transition on
``Sending`` and ``link lost`` handled by the superstate, matching
``examples/state/ble_connection.mgram``.

.. mgram:: ../../examples/lsm/ble_connection.mgram
   :caption: The BLE connection of the sensor node in the peripheral role.

**High complexity (OTA update):** the firmware update over the air (OTA) with
two composite states (``Download`` and ``Bootloader``), matching
``examples/state/ota_update.mgram``. Here the linear notation shows its
strength for complex statecharts: the main path reads top to bottom, all four
abort and rollback transitions share one vertical lane back to
``Running v2.3``, and the whole machine fits into two lanes without layout
hints.

.. mgram:: ../../examples/lsm/ota_update.mgram
   :caption: The firmware update from download to confirmed image, with all
             abort and rollback paths sharing one lane to ``Running v2.3``.

**History, folding and internal transitions (operating modes):** the sensor
node's top-level operating modes, demonstrating folded substates
(``Sensing ...``), deep history (``H*``) on ``Active``, an internal transition
stub (``TICK / poll radio``), a guarded choice and ``highlight`` on the
``[else]`` branch.

.. mgram:: ../../examples/lsm/sensor_modes.mgram
   :caption: Sensor-node operating modes using deep history, folding, an
             internal transition and a highlighted branch.

Notation
--------

.. mgram-catalog:: lsm
   :caption: States, rails, nesting guides, initial and history transitions,
             internal stubs and shared vertical lanes.

Complexity
----------

- Each row takes 24 px, so ``size medium`` (720 × 540 px) holds about 21 rows
  and ``size tall`` (720 × 1000 px) about 40 rows.
- When a statechart exceeds ``size tall``, collapse composite states with
  ``fold`` for an overview and link a folded state to a detail diagram with
  ``detail=``.
- Avoid putting long code blocks in action labels; keep each action to a short
  brief after ``/``.

Typical mistakes:

- Missing top-level or composite-state ``initial`` transition, or an
  ``initial`` whose target lies outside its composite state: the ``initial``
  check reports both.
- A transition with the ``history`` flag targeting a state without a
  ``history`` declaration: the ``history`` check reports it.
- Two ``on`` transitions in the same state with the same trigger: merge them
  into one ``on`` choice block with ``when`` guards (reported by
  ``ambiguous``).
- A choice with fewer than two branches or a ``when`` branch after ``else``:
  the ``choice`` check reports both.
