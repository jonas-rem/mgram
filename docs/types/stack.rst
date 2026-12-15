Architecture stack diagrams
===========================

An architecture stack diagram shows the structure of a whole project or
subsystem as horizontal layers of component cards, nested groups and
optional vertical cross-cutting bands (``aside``). Layer names share a
title column on the left, which keeps the diagram compact: no layer spends
a header row on its name. It focuses on containment and hierarchy
without point-to-point arrows.

When to use it
--------------

Use a stack diagram when the reader needs a map of all major components at
a glance: interfaces, application services, protocol edge, storage, devices
and cross-cutting tooling. Each block can carry ``detail=`` to link to a
deeper diagram in Sphinx HTML.

Use another type when:

- the dependencies or interfaces between parts matter: use a
  :doc:`component`;
- execution contexts, blocking rules and hand-over seams matter: use
  :doc:`layers`;
- hardware buses and power rails matter: use a :doc:`block`.

The type has no placer and no positions. Layers stack top to bottom in
source order; children inside a ``layer`` or ``group`` sit side by side.
Use ``cols=N`` to wrap children into a grid, ``row { ... }`` for explicit
asymmetric rows, and ``span=N`` to give a block or group more column
weight. An ``aside`` stands vertically alongside the stack (right by
default, or ``left``) and stretches to match its height.

Example
-------

The source is in ``examples/stack/`` of the repository. It shows the
architecture of `flownexus <https://flownexus.org>`_, a Lightweight M2M
(LwM2M) device management platform for Zephyr devices.

.. mgram:: ../../examples/stack/iot_platform.mgram
   :caption: Whole-project overview read from the bottom up: the highlighted
             left column traces telemetry from the device to the UI, the
             middle column the downlink path.

Notation
--------

.. mgram-catalog:: stack
   :caption: Layers, nested groups, weighted spans, highlight and shade
             styles, and a cross-cutting aside.

Complexity
----------

- ``size medium`` fits 4–5 layers comfortably; ``size large`` fits 5–6
  layers with wider grids and an aside.
- When a layer holds more than 4–5 blocks, set ``cols=`` or split it with
  ``row { ... }`` so block labels wrap cleanly without triggering
  ``label-fit``.
