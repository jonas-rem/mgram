Choose a diagram type
=====================

Select the type from the question that the diagram must answer. Each type
has its own page with examples and limits.

.. list-table::
   :header-rows: 1
   :widths: 14 30 18 38

   * - Type
     - Answers the question
     - Layout
     - Use another type when
   * - :doc:`types/component`
     - Which parts make up the system, on which device or layer, and which
       part uses which?
     - placer, top to bottom
     - the diagram shows data and trust (DFD) or the types inside a part
       (class)
   * - :doc:`types/dfd`
     - Which data flows between processes, stores and external entities, and
       which flows cross a trust boundary?
     - placer, left to right
     - the order of messages in time matters (sequence), or the diagram
       shows the structure of code (component, class)
   * - :doc:`types/sequence`
     - In which order do the participants exchange messages, and who waits
       for whom?
     - source order, no placer
     - the reaction depends on the state of one participant (state), or
       the order does not matter (component, DFD)
   * - :doc:`types/state`
     - Which states does one object or subsystem have, and which event
       moves it from one to the next?
     - placer, top to bottom
     - several participants and their messages matter (sequence)
   * - :doc:`types/class`
     - Which types does the code define, and which inherits from, owns or
       uses which?
     - placer, top to bottom
     - the parts are deployable units, not types (component)
   * - :doc:`types/hydraulic`
     - How do the pipes of a heating system connect heat pump, storage tanks,
       valves and heating circuits?
     - by hand, ``at X,Y`` on each element
     - the diagram shows software or data, not water and electric wiring

The abbreviation DFD means data flow diagram.

For the documentation of a software system, the types work together:

- a component diagram is the overview, one block per device or layer;
- a DFD of the same system shows the data paths for a threat model;
- a sequence diagram shows one protocol or procedure between the blocks;
- a state diagram shows the behaviour of one block;
- a class diagram shows the types inside one block.

Rules for all types:

- One diagram answers one question. When a diagram does not fit its size
  setting, split it into an overview diagram and detail diagrams
  (``detail=<file>``) before you select the next size setting.
- Use ``size medium`` (720 × 540 px) for a diagram in a text column.
  ``large`` (1100 × 720 px) needs the full width of a browser window or an
  A4 page in landscape. ``tall`` (720 × 1000 px) fits a text column and the
  height of an A4 page in portrait, for diagrams that grow downwards:
  sequences, state machines and layered architectures.
