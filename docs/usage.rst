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
   multigram render plan.mgram --theme theme.toml --png plan.png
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
      :theme: theme.toml

   .. multigram-catalog:: dfd

Options:

- ``:caption:`` is the caption of the figure;
- ``:name:`` is a label for ``:ref:``;
- ``:size:`` (``small``, ``medium``, ``large`` or ``tall``) replaces the
  size setting of the source;
- ``:align:`` (``left``, ``center`` or ``right``) aligns the figure;
- ``:theme:`` is a theme file relative to the document; it replaces
  ``multigram_theme``.

Behaviour in the build:

- Each finding and each syntax error is a Sphinx warning with the file and
  line of the source, so ``sphinx-build -W`` fails on a finding.
- HTML output is inline SVG. An element with ``detail=<file>`` links to the
  figure that includes that file in any document of the project. Of several
  such figures, the target is the first one without ``:size:`` and
  ``:theme:``, by document name, then by line. A detail file that no
  document includes gives a warning.
- A diagram wider than the text column shrinks with the column down to 90 %
  of its size; below that, the figure scrolls horizontally, and a shadow at
  the left or right edge shows that content is hidden there.
- LaTeX output is PDF, made with cairosvg. Other builders show the title of
  the diagram in brackets.
- ``multigram_theme`` in ``conf.py`` takes a theme file relative to the
  configuration directory or a ``multigram.Theme``. The default is the
  default theme.

Themes
------

The default theme draws dark lines on white. A theme file in TOML changes
colours, fonts, font sizes, the corner radius of lines and the CSS of style
classes; each key it does not set keeps the value of the default theme. The theme is presentation, so
the diagram source does not name it.

.. literalinclude:: theme.toml
   :language: toml

``corner_radius`` rounds each corner of a line, in px; at a short jog the
radius shrinks to half the shorter segment, and the segment into a head
stays straight. Without it, ``state``, ``class``, ``component`` and ``dfd``
use 8 px, ``hydraulic`` and ``sequence`` draw sharp corners (0).

An unknown key is an error that lists the valid keys. The SVG embeds the CSS
of the style classes that the diagram uses.

Select the theme file in one of these places:

- command line: ``--theme FILE`` on ``render`` and ``catalog``;
- Python: ``multigram.render(text, theme=...)`` takes a path or a
  ``multigram.Theme``;
- Sphinx: ``multigram_theme`` in ``conf.py``, or ``:theme:`` on one
  directive.

SVG files, PNG and PDF paint the background of the theme. Inline SVG in HTML
is transparent with the default white background, so the page shows
through; with another background it paints it.

.. multigram:: ../examples/component/system.mgram
   :caption: The component example with the theme file above.
   :name: theme-file
   :theme: theme.toml
