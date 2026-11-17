Hardware block diagrams
=======================

A hardware block diagram shows the parts of a device and how they connect:
integrated circuits (ICs) and modules inside a package (a system in package,
SiP, or a system on chip, SoC) or on a board, buses that several parts
share, and the power tree from the sources over the regulators to the rails.

When to use it
--------------

Use a block diagram when the reader must see which part talks to which over
which bus, and which rail supplies each part: the hardware of an IoT
(Internet of Things) node, a sensor board, a gateway.

Use another type when:

- the parts are software components or whole devices of a system: use a
  :doc:`component`;
- the diagram shows the fields of a register or a frame on the bus: use a
  :doc:`packet`;
- the order of the transfers on a bus matters: use a :doc:`sequence`.

Buses, rails and tags
---------------------

A ``bus`` or ``rail`` is a bar. Write one line from the controller into the
bar and one line from the bar to each device, for example ``link cpu ->
i2c`` and ``link i2c -> sht``. Without ``w`` the bar is as wide as its
devices side by side, so the devices hang under it on straight lines; one
bar replaces a line per device. The ``bar`` check reports a bar with fewer
than three lines: draw a direct line instead.

A rail with the option ``tags`` draws each line to a block or source as a
tag inside that element, for example the red ``1V8`` in the sensor box. The
rail then keeps only its supply line and the lines to frames, so the power
tree takes no room among the signal lines. ``tag`` on one line does the same
for that line; the tag shows the label of the line, else line 1 of the
label of the rail.

The placer lays the diagram out from top to bottom. A power tree above the
package costs three rows. ``col=0`` on the package puts it in the first
column, so the power tree stands beside it.

Examples
--------

The source is in ``examples/block/`` of the repository.

**High complexity:** an LTE-M asset tracker with 17 parts, ``size large``
(1100 × 720 px). The two rails tag the parts that they supply; the hints
``col`` and ``row`` put the power tree beside the SiP and remove crossings.

.. multigram:: ../../examples/block/tracker.mgram
   :caption: The hardware of an LTE-M asset tracker.

Notation
--------

.. multigram-catalog:: block
   :caption: Element kinds and lines of a hardware block diagram.

Complexity
----------

- ``size large`` holds about 18 parts in five rows when the rails use
  ``tags``. Without tags, each supplied part adds a long power line.
- A bus with many devices is as wide as these devices: more than five
  devices of 5 grid units on one bus do not fit ``size medium``.
- Show the internal blocks of a SiP only if the reader needs them; else
  draw the SiP as one block.

Typical mistakes:

- A line from the controller to each device of a bus: use a ``bus``.
- Power lines from the rails to all parts: use ``tags`` on the rail.
- A bar between two parts only: the ``bar`` check reports it.
