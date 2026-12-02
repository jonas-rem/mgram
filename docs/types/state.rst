Statecharts
===========

A statechart (``state``) shows the states of one object or subsystem and the
transitions between them, each labelled ``event [guard] / action``. It is
the two-dimensional UML (Unified Modeling Language) notation for event-driven
behaviour: connection handling, power modes, update procedures, protocol state.

When to use it
--------------

Use a statechart when the reaction to an event depends on what
happened before: a BLE (Bluetooth Low Energy) connection that is idle,
advertising or connected, a duty cycle of sleep and measurement, a firmware
update with a check and a rollback. Internal activities (``entry /``,
``do /``, ``exit /``) show what a state does; a composite state groups
substates that share a transition, such as an abort.

Use another type when:

- the machine has deep nesting, history pseudostates or many transitions
  where two-dimensional box layout becomes crowded: use :doc:`lsm`;
- the messages between several participants matter more than the state of
  one: use a :doc:`sequence`;
- the diagram shows a flow of data and not of control: use a :doc:`dfd`;
- the machine has only two or three states with one event each: a sentence
  or a table reads faster.

The type has a placer, which lays the machine out from top to bottom along
the transitions. A transition keeps its direction unless it closes a cycle
with the transitions written before it, so write the main path first: then
the back transitions point upwards. A transition can start or end at the
frame of a composite state, which then enters at its own initial state.

Examples
--------

The sources are in ``examples/state/`` of the repository. All examples show
the sensor node of the :doc:`dfd` examples.

**Low complexity:** the measurement duty cycle with a choice, ``size
medium`` (720 × 540 px), no hints.

.. mgram:: ../../examples/state/duty_cycle.mgram
   :caption: The sensor node sleeps, measures and stores a record only when
             the value has changed.

**Composite state:** the BLE connection, with a composite state that the
link loss leaves as a whole and a self-transition. One transition names the
side of its end (``idle.w``), so that it does not cross its opposite.

.. mgram:: ../../examples/state/ble_connection.mgram
   :caption: The BLE connection of the sensor node in the peripheral role.

**Main path, vertical:** the image states of a firmware upload.
``align`` puts the main path on one axis, so its transitions run straight
down through the middle of each state. The transitions back and the one
that skips a state name the sides of their ends (``verify.w -> idle.w``,
``recv.e -> pending.e``), so that they run in a lane beside the path.

.. mgram:: ../../examples/state/dfu_image.mgram
   :caption: The image states of a firmware upload, with the aborts back to
             ``DFU_IDLE``.

**Main path, horizontal:** the flash write buffer, with the flag
``horizontal`` and ``align``. The transition back runs above the path (``.n``), the aborts
below it (``.s``).

.. mgram:: ../../examples/state/write_buffer.mgram
   :caption: The flash write buffer fills, flushes and starts again.

**High complexity:** the firmware update over the air (OTA) with two
composite states, ``size tall`` (720 × 1000 px), no hints. A machine of this
size reads downwards, so ``tall`` fits it better than ``large``.

.. mgram:: ../../examples/state/ota_update.mgram
   :caption: The firmware update from the download to the confirmed image,
             with the paths back to the old image.

Notation
--------

.. mgram-catalog:: state
   :caption: States, pseudo-states and transitions.

Complexity
----------

- A state with one activity is about 40 px high and a transition between
  two rows about 50 px long, so ``size medium`` holds about five rows of
  states and ``size tall`` about nine.
- A machine with more than about twelve states needs a split: draw a
  composite state as one state in the overview and give it ``detail=`` to a
  diagram of its substates.
- Each back transition takes a column beside the main path. More than three
  or four back transitions to one state make that state a hub; a composite
  state with one transition from its frame replaces them.

Typical mistakes:

- No initial state, or a second one in the same region: the ``initial``
  check reports both.
- Two transitions from one state on the same event without guards: the
  machine is ambiguous. The ``ambiguous`` check reports it.
- A choice with a branch without a guard: write ``[else]`` on the default
  branch.
- Actions as states: a state lasts until an event; a short action belongs
  to the transition (``/ reset``) or to ``entry /``.
