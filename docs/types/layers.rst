Layer diagrams
==============

A layer diagram shows the execution contexts of one device as bands, from
the interrupts at the top to the application or the driver at the bottom.
Each layer names its rule, for example ``blocking forbidden``, and holds the
parts that run in it as cells side by side. A seam between two layers names
the mechanism that hands work from one to the next.

When to use it
--------------

Use a layer diagram when the reader must know where code may block and how
work crosses from one context to the next: an ISR that posts to a work
queue, a thread that reads a message queue, a driver that may erase flash.
Write one layer per execution context, each with its rule, and a seam per
hand-over that names the call or the queue (``k_work_submit()``, a FIFO).

Use another type when:

- the dependencies between the parts matter, not their context: use a
  :doc:`component`;
- the order of the calls and messages matters: use a :doc:`sequence`;
- the duration and timing of the work matter: use a :doc:`gantt`.

The type has no placer and no positions. The order of the statements sets
the order of the layers and seams. A layer takes the full width of the size
setting, and its cells share it in equal parts. A cell text wraps to the
cell width. A line that starts with ``!`` marks a violation, for example a
call that blocks in a layer that forbids it; it shows in red. The flag
``pipe`` draws an arrow from each cell to the next, ``highlight`` marks the
layer the diagram is about in the highlight colours, and ``shade`` a layer of
context.

Examples
--------

The sources are in ``examples/layers/`` of the repository.

**Firmware update:** an MCUmgr image upload over UART, from the transport
contexts through the SMP work queue to the flash driver.

.. multigram:: ../../examples/layers/mcumgr.mgram
   :caption: Only the flash layer may block; the transport contexts only
             post.

**Sensor node:** from the data-ready interrupt to the BLE notification.

.. multigram:: ../../examples/layers/sensor_node.mgram
   :caption: The measurement thread hands samples by value to the BLE
             thread; the interrupts only give a semaphore.

Notation
--------

.. multigram-catalog:: layers
   :caption: Layers with a rule, cells, a violation, a pipeline, seams, a
             highlight layer and a shaded layer.

Complexity
----------

- A layer with one line of cell text takes about 80 px, a seam 34 px.
  ``size medium`` holds about 5 layers with seams, ``tall`` about 9.
- With ``size medium``, a layer of 4 cells gives each cell about 150 px.
  Beyond 5 cells, split the layer or use ``size large``.

Typical mistakes:

- A layer without its rule: the ``rule`` check reports it. Write the rule
  as the second label line: ``layer : Work queue | blocking allowed {``.
- A seam above the first or below the last layer, or two seams in a row:
  the ``seam`` check reports it.
- A long identifier in a narrow cell: it does not wrap, and the
  ``label-fit`` check reports it. Give the layer fewer cells.
- An id equal to a flag: ``layer highlight : ...`` sets the flag
  ``highlight``; write ``layer smp highlight : ...`` for a layer with the id
  ``smp``.
