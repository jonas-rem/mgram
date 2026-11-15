Class diagrams
==============

A class diagram shows the types of a program and how they relate: classes,
interfaces, enumerations and structs with their attributes and operations,
and the lines for inheritance, realization, association, aggregation,
composition and dependency. It is the UML (Unified Modeling Language)
notation for the structure of code.

When to use it
--------------

Use a class diagram when the reader must see the shape of an interface and
its implementations, which object owns which, or which types a module
exposes: a driver abstraction, a storage layer, the data records that a
protocol carries. Show the members that explain the design; leave out the
others.

Use another type when:

- the diagram shows deployable parts and their dependencies, not types: use
  a :doc:`component`;
- the behaviour of one object depends on its state, for example a connection
  or an update procedure: use a :doc:`state`;
- the order of calls between objects matters: use a :doc:`sequence`.

The type has a placer, which lays the diagram out from top to bottom. A
parent class or interface sits above the classes that inherit from it or
realize it, and a whole sits above its parts. Members are label lines; a
line with parentheses is an operation, and the box grows with its members.

Examples
--------

The sources are in ``examples/class/`` of the repository. All examples show
the firmware of the climate sensor of the :doc:`dfd` examples: a sensor node
with Bluetooth Low Energy (BLE), a gateway and a cloud backend. All examples
use the placer without hints.

**Low complexity:** one interface, two drivers that realize it and the
record that they fill, ``size medium`` (720 × 540 px).

.. multigram:: ../../examples/class/sensor_driver.mgram
   :caption: Both humidity sensors implement one driver interface.

**Medium complexity:** eight types with aggregation, composition,
multiplicities and an enumeration.

.. multigram:: ../../examples/class/measurement.mgram
   :caption: The measurement path in the firmware of the sensor node.

**High complexity:** eleven classes in four packages, ``size large``
(1100 × 720 px). The two inheritance trees and the packages keep it
readable; more classes need a split by package.

.. multigram:: ../../examples/class/firmware_model.mgram
   :caption: The classes of the sensor node firmware by package.

Notation
--------

.. multigram-catalog:: class
   :caption: Element kinds and relations of a class diagram.

Complexity
----------

- A class with five members is about 100 px high, so ``size medium`` holds
  about eight classes in three rows. Long signatures widen the boxes: write
  parameter types only where they explain the design.
- ``size large`` holds about twelve classes. Before you select it, consider
  one diagram per package, with a component diagram as the overview.
- ``size tall`` (720 × 1000 px) fits a deep inheritance tree in a text
  column.

Typical mistakes:

- All members of each class: the diagram becomes a header file. Show the
  members that the relations need.
- ``inherits`` from an interface: a class implements an interface with
  ``realizes``. The ``inherit-kind`` check reports it.
- Aggregation where association is meant: use a diamond only when one
  object holds the other. A composition means that the part does not exist
  without the whole.
- A dependency line for each use of a type in a signature: show the
  dependencies that cross a module boundary.
