Data flow diagrams
==================

A data flow diagram (DFD) shows which data flows between processes, data
stores and external entities, and which flows cross a trust boundary. It is
the base of a threat model in the sense of Shostack, *Threat Modeling*: each
flow that crosses a trust boundary is a place to look for threats.

When to use it
--------------

Use a DFD when the reader must see where data goes and who trusts whom: a
threat model, a privacy review, the data paths of a device from sensor to
cloud. The checks require a label on each flow and a process at one end of
each flow.

Use another type when:

- the order of messages in time matters, for example a protocol handshake:
  use a sequence diagram;
- the diagram shows the structure of code (classes, components): a DFD
  shows data, not dependencies;
- the diagram shows water pipes: use a :doc:`hydraulic`.

The type has a placer: a source without ``at`` gets a layout in columns
along the flow. ``col`` and ``row`` on an element move it to another cell,
and the placer computes all gaps and routes again.

Write one ``flow`` statement per data flow. All flows between two elements
share one line, with an arrow head at each end that receives data. The
label of the line has a row per flow. When the flows run both ways, each row
shows the direction of its flow along the labelled segment: ``notify →``,
``← firmware``, ``↑ pub key``. Flows that name other sides (``gw.n``) or
have ``via`` get a line of their own. The flag ``separate`` on the first line
draws a line per flow.

Examples
--------

The sources are in ``examples/dfd/`` of the repository. All examples use the
placer.

**Low complexity:** a context diagram, one process and its external
entities.

.. multigram:: ../../examples/dfd/sensor_context.mgram
   :caption: The sensor node exchanges data with three external entities.

**Overview and detail:** the overview shows each subsystem as one
multiprocess with ``detail=``. In HTML, a click on the element opens the
detail diagram; the two stacked sheets in the element mark the link. The
flag ``highlight`` marks the process under analysis in the detail diagram.

.. multigram:: ../../examples/dfd/system_overview.mgram
   :caption: Overview: the sensor node links to its detail diagram.

.. multigram:: ../../examples/dfd/sensor_node.mgram
   :caption: Detail: the processes and stores inside the microcontroller of
             the sensor node; the bootloader is under analysis.

**With groups:** three trust boundaries and one external entity, ``size
large`` (1100 × 720 px).

.. multigram:: ../../examples/dfd/sensor_to_cloud.mgram
   :caption: Readings flow from the sensor node over the gateway to the cloud
             backend.

**High complexity:** the full system in one diagram, 18 elements in five
trust boundaries, ``size large``. It is at the limit of what reads well; the
overview and detail diagrams above show the same system in smaller parts.

.. multigram:: ../../examples/dfd/sensor_system.mgram
   :caption: The full system from sensor firmware to cloud backend and phone
             app.

Symbols
-------

.. multigram-catalog:: dfd
   :caption: Element kinds of a data flow diagram.

Complexity
----------

- ``size medium`` (720 × 540 px) holds about 8 elements from left to right,
  or 10 to 12 when they form two or three rows. The labels of the flows set
  the width of the gaps between columns, so short labels give room for more
  elements.
- A diagram with more than one trust boundary and more than about 12
  elements needs ``size large``. Before you select ``large``, try an
  overview with ``detail=`` links.
- Split by trust boundary: the overview shows each boundary as one
  multiprocess, and a detail diagram shows the inside of one boundary with
  the external entities that it exchanges data with.
- A long, thin diagram reads poorly in a text column. When the flow is a
  chain, the flag ``vertical`` lays it out from top to bottom.

Typical mistakes:

- A flow between two stores or two external entities: data moves only
  through a process. The ``flow-process`` check reports it.
- A flow without a label: the label names the data, not the protocol alone
  (``readings``, not only ``BLE``).
- Many hints to repair a layout: one or two ``row`` or ``col`` hints are
  normal. When a diagram needs more, the diagram usually shows too much.
