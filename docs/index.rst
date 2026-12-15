mgram
=====

mgram renders diagrams from text files. A source file (``.mgram``) names
its diagram type in the first line and lists elements and connections. The
elements sit on a grid, and lines run orthogonally from port to port. Each
render runs readability checks: a finding names the source line and proposes
a fix. Text is never scaled down to make a diagram fit its size setting.

These pages help a human or an agent select the diagram type for a need and
show what each type renders. The quick start comes from ``mgram help`` and
the syntax of a type comes from ``mgram help <type>`` (add ``-v`` for the
full workflow, placer rules and domain guidelines).

.. toctree::
   :maxdepth: 1

   choose
   usage
   development

.. toctree::
   :caption: Architecture
   :maxdepth: 1

   types/component
   types/block
   types/layers
   types/stack
   types/class

.. toctree::
   :caption: Behaviour
   :maxdepth: 1

   types/sequence
   types/state
   types/lsm
   types/gantt

.. toctree::
   :caption: Data
   :maxdepth: 1

   types/packet

.. toctree::
   :caption: Threat modeling
   :maxdepth: 1

   types/dfd
   types/ceremony

.. toctree::
   :caption: Building services
   :maxdepth: 1

   types/hydraulic
