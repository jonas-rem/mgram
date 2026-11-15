Usage
=====

Install
-------

.. code-block:: sh

   pip install 'multigram[png,sphinx]'

The extra ``png`` adds PNG and PDF (Portable Document Format) output with
cairosvg; it needs the system library libcairo. The extra ``sphinx`` adds
Sphinx. SVG (Scalable Vector Graphics) output needs no extra.

Command line
------------

``render`` reads a file or stdin and writes the SVG to stdout. Findings go to
stderr, one per line, as ``FILE:LINE: check: message; fix: proposal``.

.. code-block:: sh

   multigram render plan.mgram > plan.svg
   multigram render - < plan.mgram --png plan.png
   multigram render plan.mgram --json | jq '.findings[].line'
   multigram help dfd              # syntax, kinds, ports and checks of a type
   multigram types                 # list the diagram types

Exit codes:

- 0: no finding;
- 1: one or more findings;
- 2: syntax, usage or output error.

The check workflow: render, fix each finding at the line that it names,
render again until the exit code is 0, then look at the PNG. A finding that
cannot be avoided gets ``allow <check> : <reason>`` in the source, so a
review sees the exception.

``multigram freeze FILE`` writes the cells that the placer computes as
``col`` and ``row`` on each element and group. The render stays the same;
then change single values. ``col=N`` and ``row=N`` are hints: the placer
keeps them and computes everything else.

Sphinx
------

Add the extension in ``conf.py``:

.. code-block:: python

   extensions = ["multigram.sphinx"]

Include a diagram from a file. The path is relative to the document, as for
``figure``. The source can also be the content of the directive.

.. code-block:: rst

   .. multigram:: diagrams/overview.mgram
      :caption: The claim of the figure.
      :name: fig-overview
      :size: large
      :align: center

   .. multigram-catalog:: dfd

Options:

- ``:caption:`` is the caption of the figure;
- ``:name:`` is a label for ``:ref:``;
- ``:size:`` (``small``, ``medium``, ``large`` or ``tall``) replaces the
  size setting of the source;
- ``:align:`` (``left``, ``center`` or ``right``) aligns the figure.

Behaviour in the build:

- Each finding and each syntax error is a Sphinx warning with the file and
  line of the source, so ``sphinx-build -W`` fails on a finding.
- HTML output is inline SVG. An element with ``detail=<file>`` links to the
  figure that includes that file in any document of the project. A detail
  file that no document includes gives a warning.
- A diagram wider than the text column shrinks with the column down to 90 %
  of its size; below that, the figure scrolls horizontally.
- LaTeX output is PDF, made with cairosvg. Other builders show the title of
  the diagram in brackets.
- ``multigram_theme`` in ``conf.py`` takes a ``multigram.Theme``. The default
  is the built-in theme.
