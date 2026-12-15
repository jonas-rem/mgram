Choose a diagram type
=====================

Find the question that the figure must answer in the first column. Each
type has its own page with examples and limits. The abbreviation DFD means
data flow diagram.

Architecture
------------

.. list-table::
   :header-rows: 1
   :widths: 28 18 22 32

   * - Question the figure answers
     - Type
     - Typical size
     - Use another type when
   * - Which parts make up the system, on which device or layer, and which
       part uses which?
     - :doc:`types/component`
     - ``medium``: about 10 components; ``tall``: a whole system by device
     - the diagram shows data and trust (DFD) or the types inside a part
       (class)
   * - Which ICs and modules make up a device, over which bus does each
       part connect, and which rail supplies it?
     - :doc:`types/block`
     - ``large``: about 18 parts with a power tree
     - the parts are software components or whole devices (component)
   * - In which execution context does each part run, where may it block,
       and which mechanism hands work from one context to the next?
     - :doc:`types/layers`
     - ``medium``: about 5 layers with seams
     - the dependencies of the parts matter (component), or the order of
       the calls (sequence)
   * - How is the whole project or subsystem structured into layers,
       nested groups and cross-cutting concerns?
     - :doc:`types/stack`
     - ``medium``: 4–5 layers; ``large``: 5–6 layers with grids and an aside
     - the dependencies between parts matter (component), or execution
       contexts and blocking rules matter (layers)
   * - Which types does the code define, and which inherits from, owns or
       uses which?
     - :doc:`types/class`
     - ``medium``: about 8 classes; ``large``: about 12
     - the parts are deployable units, not types (component)

Behaviour
---------

.. list-table::
   :header-rows: 1
   :widths: 28 18 22 32

   * - Question the figure answers
     - Type
     - Typical size
     - Use another type when
   * - In which order do the participants exchange messages, and who waits
       for whom?
     - :doc:`types/sequence`
     - ``medium``: 5 participants, 16 messages; ``large``: 7 and 23
     - the reaction depends on the state of one participant (state), or
       the order does not matter (component, DFD)
   * - Which states does one object or subsystem have, and which event
       moves it from one to the next?
     - :doc:`types/state`
     - ``medium``: 5 rows of states; ``tall``: about 12 states
     - several participants and their messages matter (sequence), or deep
       nesting and many transitions crowd 2D boxes (lsm)
   * - Which events, actions, choices and history transitions belong to each
       state in a deeply nested hierarchical state machine?
     - :doc:`types/lsm`
     - ``medium``: about 21 rows; ``tall``: about 40 rows
     - a small machine where 2D shape shows a cycle at a glance (state), or
       several participants exchange messages (sequence)
   * - How long does each activity take, when does it start, and which
       activity waits for which?
     - :doc:`types/gantt`
     - ``medium``: about 16 rows; ``tall``: about 33
     - the order of messages matters more than their duration (sequence),
       or events decide what happens next (state)

Data
----

.. list-table::
   :header-rows: 1
   :widths: 28 18 22 32

   * - Question the figure answers
     - Type
     - Typical size
     - Use another type when
   * - Which fields does a header, record or register hold, at which bit
       and with which width?
     - :doc:`types/packet`
     - ``medium``: about 13 rows of 32 bits
     - the order of the messages (sequence) or their timing (gantt)
       matters more than their layout

Threat modeling
---------------

.. list-table::
   :header-rows: 1
   :widths: 28 18 22 32

   * - Question the figure answers
     - Type
     - Typical size
     - Use another type when
   * - Which data flows between processes, stores and external entities, and
       which flows cross a trust boundary?
     - :doc:`types/dfd`
     - ``medium``: 8 to 12 elements; ``large``: several trust boundaries
     - the order of messages in time matters (sequence), or the diagram
       shows the structure of code (component, class)
   * - Who, people and devices, passes what to whom across trust zones?
     - :doc:`types/ceremony`
     - ``medium``: 5 lanes, 14 messages; ``large``: 7 lanes, 15 messages
     - calls, replies and activations matter (sequence), or the order does
       not matter (DFD)

Building services
-----------------

.. list-table::
   :header-rows: 1
   :widths: 28 18 22 32

   * - Question the figure answers
     - Type
     - Typical size
     - Use another type when
   * - How do the pipes of a heating system connect heat pump, storage tanks,
       valves and heating circuits?
     - :doc:`types/hydraulic`
     - ``medium``: 12 to 15 elements; ``large``: two valves or circuits
     - the diagram shows software or data, not water and electric wiring

Size and combination
--------------------

Beyond the typical size, split the diagram (see the rules below). Only the
hydraulic type needs ``at X,Y`` on each element; sequence diagrams,
ceremonies, linear statecharts, Gantt charts, packet diagrams and layer
diagrams follow the source order, and the other types have a placer.

For the documentation of a software system, the types work together:

- a component diagram is the overview, one block per device or layer;
- a DFD of the same system shows the data paths for a threat model;
- a ceremony shows the steps of people and devices in a security protocol,
  for the same threat model;
- a sequence diagram shows one protocol or procedure between the blocks;
- a layer diagram shows the execution contexts of one device, from the
  interrupts to the application, and where code may block;
- a state diagram shows the behaviour of one block;
- a Gantt chart shows the timing of a procedure or a duty cycle, or the
  schedule of a project;
- a packet diagram shows the layout of a protocol header, a record or a
  register that the blocks exchange;
- a class diagram shows the types inside one block.

Three types show behaviour in time:

- ``sequence`` shows who sends which message to whom, in order. The
  vertical axis is the order of the messages, not a time scale.
- ``state`` shows which event moves one object from one state to the next.
  It has no time axis; a timeout is an event.
- ``gantt`` shows durations and start times on a time scale, for several
  components side by side. Use it when the numbers matter: 120 ms
  measurement, an advertisement every 20 s, a rollback timeout after
  30 min.

Rules for all types:

- One diagram answers one question. When a diagram does not fit its size
  setting, split it into an overview diagram and detail diagrams
  (``detail=<file>``) before you select the next size setting.
- Use ``size medium`` (720 × 540 px) for a diagram in a text column.
  ``large`` (1100 × 720 px) needs the full width of a browser window or an
  A4 page in landscape. ``tall`` (720 × 1000 px) fits a text column and the
  height of an A4 page in portrait, for diagrams that grow downwards:
  sequences, state machines and layered architectures.
