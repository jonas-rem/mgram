Component diagrams
==================

A component diagram shows the parts of a system and their dependencies:
components, plain blocks for hardware and external systems, interfaces as
balls and sockets, inside packages, nodes and layers. It is the UML (Unified
Modeling Language) notation for software architecture, and the type for
each block diagram of an architecture.

When to use it
--------------

Use a component diagram when the reader must see which part uses which: the
layers of a firmware, the services of a backend, the devices of a system and
the links between them. A ``node`` frame shows the device or runtime that a
group of components runs on, a ``layer`` frame a layer of the architecture.

Use another type when:

- the diagram shows which data flows where and across which trust boundary:
  use a :doc:`dfd`;
- the diagram shows the types inside one component: use a :doc:`class`;
- the order of messages between the parts matters: use a :doc:`sequence`.

The type has a placer, which lays the diagram out from top to bottom: a
component sits above the components that it uses, so the layers of an
architecture read downwards. ``provides`` draws the stick of an interface
ball to its provider, ``requires`` the socket of a user.

Examples
--------

The sources are in ``examples/component/`` of the repository. All examples
show the climate sensor of the :doc:`dfd` examples: a sensor node with
Bluetooth Low Energy (BLE), a gateway and a cloud backend. All examples use
the placer without hints.

**Overview and detail:** the system architecture in five blocks, ``size
medium`` (720 × 540 px). The sensor node links to the firmware diagram
below; the stacked sheets mark the link.

.. multigram:: ../../examples/component/system.mgram
   :caption: Overview: the sensor node, the gateway, the cloud backend and
             the phone app.

**Medium complexity, with layers:** the firmware of the sensor node in
three layers, with an interface that the flash driver provides. The sensor
drivers link to the class diagram of the driver interface.

.. multigram:: ../../examples/component/firmware.mgram
   :caption: Detail: the firmware architecture of the sensor node.

**High complexity:** the components of the whole system in three nodes,
``size tall`` (720 × 1000 px). The devices stack from the sensor to the
cloud, so ``tall`` fits better than ``large``.

.. multigram:: ../../examples/component/system_detail.mgram
   :caption: The components of the whole system by device.

Notation
--------

.. multigram-catalog:: component
   :caption: Element kinds and lines of a component diagram.

Complexity
----------

- ``size medium`` holds about ten components in three or four rows. Each
  frame label adds a row of about 25 px.
- ``size tall`` holds about six rows and ``size large`` about four rows of
  six components. A system with more parts needs an overview with one block
  per device and a detail diagram for each device (``detail=``).
- Nested frames cost room on each side. Use one level of frames per diagram
  where you can: nodes in the system view, layers in the firmware view.

Typical mistakes:

- Lines between all parts: show the dependencies that the reader needs for
  the question of the diagram, and label each with the protocol or call.
- A layer that only one line crosses: merge it with its neighbour.
- An interface that only one component uses: draw a ``uses`` line. An
  interface ball pays off when several components use or provide it.
- A component without lines: the ``unconnected`` check reports it.
