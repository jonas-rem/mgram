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
   * - :doc:`types/hydraulic`
     - How do the pipes of a heating system connect heat pump, storage tanks,
       valves and heating circuits?
     - by hand, ``at X,Y`` on each element
     - the diagram shows software or data, not water and electric wiring
   * - :doc:`types/dfd`
     - Which data flows between processes, stores and external entities, and
       which flows cross a trust boundary?
     - placer, with ``col`` and ``row`` hints
     - the order of messages in time matters, or the diagram shows the
       structure of code

Rules for all types:

- One diagram answers one question. When a diagram does not fit its size
  setting, split it into an overview diagram and detail diagrams
  (``detail=<file>``) before you select the next size setting.
- Use ``size medium`` (720 × 540 px) for a diagram in a text column.
  ``large`` (1100 × 720 px) needs the full width of a browser window or an
  A4 page in landscape.
