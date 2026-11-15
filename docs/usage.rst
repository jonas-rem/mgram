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
   multigram render plan.mgram --theme dark --png plan.png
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
      :theme: dark

   .. multigram-catalog:: dfd

Options:

- ``:caption:`` is the caption of the figure;
- ``:name:`` is a label for ``:ref:``;
- ``:size:`` (``small``, ``medium``, ``large`` or ``tall``) replaces the
  size setting of the source;
- ``:align:`` (``left``, ``center`` or ``right``) aligns the figure;
- ``:theme:`` is a built-in theme or a theme file relative to the document;
  it replaces ``multigram_theme``.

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
- ``multigram_theme`` in ``conf.py`` takes a theme name, a theme file
  relative to the configuration directory or a ``multigram.Theme``. The
  default is ``default``.

Themes
------

A theme sets colours, fonts, font sizes and the CSS of each style class. It
is presentation, so the diagram source does not name it. The built-in themes
are ``default`` (dark lines on white) and ``dark`` (light lines on a dark
background). Each diagram type brings colours for both, for example the pipe
colours of a hydraulic plan.

Set the theme in one of these places:

- command line: ``--theme NAME|FILE`` on ``render`` and ``catalog``;
- Python: ``multigram.render(text, theme=...)`` takes a name, a path or a
  ``multigram.Theme``;
- Sphinx: ``multigram_theme`` in ``conf.py``, or ``:theme:`` on one
  directive.

A theme file is TOML and extends a built-in theme:

.. code-block:: toml

   extends = "dark"        # default or dark; default: default
   font_size = 13          # also small_size, big_size, line_height

   [palette]               # colours of the core and of the diagram types
   fg = "#E8E8E8"
   boundary = "#FF8A80"    # trust boundary of a DFD

   [fonts]                 # html: inline SVG; file: SVG, PNG and PDF files
   html = "Inter, sans-serif"

   [styles]                # style class to CSS; {key} is a palette colour
   frame = "fill:none;stroke:{line};stroke-width:1.5"

An unknown key is an error that lists the valid keys. The SVG embeds the CSS
of the style classes that the diagram uses.

SVG files, PNG and PDF paint the background of the theme. Inline SVG in HTML
is transparent with the default white background, so the page shows
through; with another background it paints it, so a dark diagram stays
readable on a light page.

.. multigram:: ../examples/component/system.mgram
   :caption: The default theme.
   :name: theme-default

.. multigram:: ../examples/component/system.mgram
   :caption: The same diagram in the dark theme.
   :name: theme-dark
   :theme: dark
