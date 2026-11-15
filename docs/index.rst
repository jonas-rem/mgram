multigram
=========

multigram renders diagrams from text files. A source file (``.mgram``) names
its diagram type in the first line and lists elements and connections. The
elements sit on a grid, and lines run orthogonally from port to port. Each
render runs readability checks: a finding names the source line and proposes
a fix. Text is never scaled down to make a diagram fit its size setting.

These pages help a human or an agent select the diagram type for a need and
show what each type renders. The syntax of a type comes from
``multigram help <type>``.

.. toctree::
   :maxdepth: 1

   choose
   usage

.. toctree::
   :caption: Diagram types
   :maxdepth: 1
   :glob:

   types/*
