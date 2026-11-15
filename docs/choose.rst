Choose a diagram type
=====================

Find the question that the figure must answer in the first column. Each
type has its own page with examples and limits.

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
   * - Which data flows between processes, stores and external entities, and
       which flows cross a trust boundary?
     - :doc:`types/dfd`
     - ``medium``: 8 to 12 elements; ``large``: several trust boundaries
     - the order of messages in time matters (sequence), or the diagram
       shows the structure of code (component, class)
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
     - several participants and their messages matter (sequence)
   * - Which types does the code define, and which inherits from, owns or
       uses which?
     - :doc:`types/class`
     - ``medium``: about 8 classes; ``large``: about 12
     - the parts are deployable units, not types (component)
   * - How do the pipes of a heating system connect heat pump, storage tanks,
       valves and heating circuits?
     - :doc:`types/hydraulic`
     - ``medium``: 12 to 15 elements; ``large``: two valves or circuits
     - the diagram shows software or data, not water and electric wiring

Beyond the typical size, split the diagram (see the rules below). Only the
hydraulic type needs ``at X,Y`` on each element; sequence diagrams follow
the source order, and the other types have a placer.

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
