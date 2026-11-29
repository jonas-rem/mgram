Usage
=====

Install
-------

.. code-block:: sh

   pip install 'mgram[png,sphinx]'

The extra ``png`` adds PNG and PDF (Portable Document Format) output with
cairosvg; it needs the system library libcairo. The extra ``sphinx`` adds
Sphinx. SVG (Scalable Vector Graphics) output needs no extra.

Command line
------------

``render`` reads a file or stdin and writes the SVG to stdout. Findings go to
stderr, one per line, as ``FILE:LINE: check: message; fix: proposal``.

.. code-block:: sh

   mgram render plan.mgram > plan.svg
   mgram render - < plan.mgram --png plan.png
   mgram render plan.mgram --json | jq '.findings[].line'
   mgram render plan.mgram -o plan.svg --map plan.json
   mgram render plan.mgram --theme theme.toml --png plan.png
   mgram help                  # quick start and type list
   mgram help dfd              # syntax, kinds, ports, checks and example
   mgram help -v dfd           # include placer rules and domain guidelines
   mgram types                 # list the diagram types

Exit codes:

- 0: no finding;
- 1: one or more findings;
- 2: syntax, usage or output error.

The check workflow: render, fix each finding at the line that it names,
render again until the exit code is 0, then look at the PNG. A finding that
cannot be avoided gets ``allow <check> : <reason>`` in the source, so a
review sees the exception.

``--map FILE`` writes the element map as JSON (see `Element references`_);
``--map -`` writes it to stdout instead of the SVG and cannot be combined
with ``--json`` or ``-o -``.

Diagram syntax
--------------

Source files end in ``.mgram``. The first line names the diagram type and its
flags:

.. code-block:: text

   hydraulic legend
   heatpump wp at 3,8 h=6 : HP1 | Air-to-water heat pump
   ufh fbh at 14,8 h=6 : UFH | Underfloor heating
   vl wp.vl -> fbh.vl flow
   rl fbh.rl -> wp.rl

The statements are:

- ``<kind> <id> at X,Y [options] [: label]``: an element;
- ``<kind> <a>[.port] -> <b>[.port] [via X,Y ...] [options] [: label]``: a
  connection;
- ``<kind> <id> [options] [: label] {`` ... ``}``: a group with a frame;
- ``text at X,Y : label``, ``size small|medium|large|tall``,
  ``allow <check> : reason``.

Coordinates are grid units (1 unit = 20 px). Labels use ``line 1 | line 2``
(``\|`` for a literal ``|``); a line that starts with ``|`` continues the
label of the line above, for example one class member per line.

Each element takes ``detail=<file>``: the file of a detail diagram, relative
to the source file. The element gets a marker, and a check reports a missing
file. Each element, group and connection takes ``ref=A,B`` (see
`Element references`_).

Placer, hints and freeze
------------------------

A diagram type with a placer (``dfd``, ``class``, ``component``, ``block``,
``state``) accepts a source without any ``at``. The placer puts the elements
in columns along the flow, left to right (``dfd``) or top to bottom (the UML
types and ``block``); the flag ``vertical`` or ``horizontal`` changes the
direction. It keeps the members of a group together and leaves room for the
labels; the router then finds a path for each line. A connection that names a
bare id attaches to the side of the element that faces the other end; several
connections on one side spread along it. An end moves along its side, or to a
neighbouring side if the source names none, where that saves the line a
corner.

Each element and each group sits in a cell of its block (the diagram or the
group around it). ``col=N`` and ``row=N`` replace the column and the order
across the flow that the placer would compute; it computes the rest,
including all gaps and routes. ``align <id> <id> ...`` puts the centres of
the named elements on one axis along the flow, for example the main path of a
state machine; the lines between them then run straight through the middle of
each box. The elements lie in different columns and share one group (or
none); an element is in at most one ``align``. ``mgram help dfd`` explains
the rules.

``mgram freeze FILE`` writes the cells that the placer computes as ``col``
and ``row`` on each element and group and leaves all other text as it is; the
render stays the same. Then change single values. ``mgram freeze -`` reads
stdin and writes stdout. ``at X,Y`` on each element is the manual mode, and
``via`` fixes a route by hand.

Python API
----------

.. code-block:: python

   import mgram

   d = mgram.render(text, base=".", size="large")  # size replaces the source; raises MgramError
   d.svg, d.svg_inline, d.findings
   d.elements                          # [{id, refs, kind, bbox: [x, y, w, h]}], connections add points
   d.png("plan.png")
   mgram.freeze(text)                  # source with the placer's cells

Sphinx
------

Add the extension in ``conf.py``:

.. code-block:: python

   extensions = ["mgram.sphinx"]

Include a diagram from a file. The path is relative to the document, as for
``figure``. The source can also be the content of the directive.

.. code-block:: rst

   .. mgram:: diagrams/overview.mgram
      :caption: The claim of the figure.
      :name: fig-overview
      :size: large
      :align: center
      :theme: theme.toml

   .. mgram-catalog:: dfd

Options:

- ``:caption:`` is the caption of the figure;
- ``:name:`` is a label for ``:ref:``;
- ``:size:`` (``small``, ``medium``, ``large`` or ``tall``) replaces the
  size setting of the source;
- ``:align:`` (``left``, ``center`` or ``right``) aligns the figure;
- ``:theme:`` is a theme file relative to the document; it replaces
  ``mgram_theme``.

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
- ``mgram_theme`` in ``conf.py`` takes a theme file relative to the
  configuration directory or a ``mgram.Theme``. The default is the
  default theme.
- ``mgram_ref_resolver`` in ``conf.py`` is a callable
  ``(app, fromdocname, ref) -> URL or None``. Each element, group and
  connection links to the URL of its first reference that resolves; its
  tooltip lists all its references. Unresolved references are silent; the
  resolver can warn. Hovering one part of a linked element (a connection:
  line and label) highlights all its parts. Inside the outline of an element
  with ``detail=``, the detail link is on top.

Element references
------------------

Labels hold plain text, so references are an option. Each element, group and
connection takes ``ref=A`` or ``ref=A,B``; nothing is drawn:

.. code-block:: text

   process parser ref=REQ_12,SWC_PARSE : Parser
   flow sensor -> parser ref=FLW_NOR : readings

The SVG wraps what each statement draws in
``<g data-id="<id>" data-refs="<ref> <ref>">``; ``data-refs`` is left out
without references. The id is the DSL id (an element without an id:
``@<line>``); a connection's is ``a->b`` as written, ports included, and a
repeated one is ``a->b#2``. A statement drawn in layers, for example a line
and its label above all lines, is several ``<g>`` with one id. A connection
line with references also gets an invisible 10 px wide stroke
(``mg-hit``) as its hit area. Connections that share one line (the default
of ``dfd`` flows between the same two elements) are drawn in the ``<g>`` of
the first, which carries the references of all of them; the flag
``separate`` gives each its own line.

``mgram.render(...).elements`` and ``render --map`` give the same data
for hit testing: a list of ``{id, refs, kind, bbox: [x, y, w, h]}`` in SVG
user units, in source order. ``kind`` is ``element``, ``group`` or
``connection``; ``bbox`` encloses the outline, frame, line and labels of the
statement; a connection adds ``points``, its polyline.

Themes
------

The default theme draws dark lines on white. A theme file in TOML changes
colours, fonts, font sizes, the corner radius of lines and the CSS of style
classes; each key it does not set keeps the value of the default theme. The theme is presentation, so
the diagram source does not name it.

Each key in ``[palette]`` sets one colour: ``fg`` (lines, text), ``muted``
(secondary text, notes), ``bg``, ``surface`` (fill of the boxes) and
``line`` (frames, lifelines), plus the keys of the diagram types. With
``accent``, a hex colour, mgram mixes ``surface``, ``line`` and
``muted`` from the accent and ``bg`` or ``fg``; a key that the file sets
keeps its value. Text, main lines and the semantic colours of a diagram type
(pipes, trust boundaries) do not change.

``highlight`` (default ``#DF8F3A``) and ``highlight-fill`` (default
``#F9E9D8``) are the outline and fill of an element with the flag
``highlight``, for example ``state idle highlight : Idle``. The orange is
the complement of the blue accent of the showcase; it marks the element
under analysis or the main state. The flag applies to the boxes of
``state``, ``class``, ``component`` and ``block``, the elements of ``dfd``,
the ``participant`` and ``store`` of ``sequence``, the bars and milestones
of ``gantt``, the ``field`` of ``packet`` and the ``layer`` of ``layers``;
``mgram help TYPE`` lists it for each kind. ``highlight`` is never an
id. Without ``highlight-fill`` and with ``highlight`` or a hex ``bg``,
mgram mixes ``highlight-fill`` from ``highlight`` (20 %) and ``bg``. A
diagram without the flag does not change.

This showcase uses this theme file:

.. literalinclude:: theme.toml
   :language: toml

The other keys of a theme file:

.. code-block:: toml

   font_size = 13            # also small_size, big_size, line_height
   corner_radius = 6         # px of the line corners; 0: sharp

   [fonts]                   # html: inline SVG; file: SVG, PNG and PDF files
   html = "Inter, sans-serif"

   [styles]                  # style class to CSS; {key} is a palette colour
   frame = "fill:none;stroke:{line};stroke-width:1.5"

``corner_radius`` rounds each corner of a line, in px; at a short jog the
radius shrinks to half the shorter segment, and the segment into a head
stays straight. Without it, ``state``, ``class``, ``component``, ``block``
and ``dfd`` use 8 px, ``hydraulic`` and ``sequence`` draw sharp corners
(0).

An unknown key is an error that lists the valid keys. The SVG embeds the CSS
of the style classes that the diagram uses.

Select the theme file in one of these places:

- command line: ``--theme FILE`` on ``render`` and ``catalog``;
- Python: ``mgram.render(text, theme=...)`` takes a path or a
  ``mgram.Theme``;
- Sphinx: ``mgram_theme`` in ``conf.py``, or ``:theme:`` on one
  directive.

SVG files, PNG and PDF paint the background of the theme. Inline SVG in HTML
is transparent with the default white background, so the page shows
through; with another background it paints it.

Agent skill
-----------

The CLI is self-documenting for AI coding agents without installing a skill:
``mgram help -v`` prints the full diagram workflow and type descriptions,
and ``mgram help -v <type>`` prints the syntax, checks, placer rules, domain
guidelines and an example for each type.

``skills/mgram/`` is an optional thin skill wrapper for skill-aware agents
(Claude Code, Codex, Antigravity and others) that points the agent to those
commands and reminds it to inspect the rendered PNG. Install it from the
repository for one project or for all projects:

.. code-block:: sh

   ln -s "$PWD/skills/mgram" /path/to/project/.claude/skills/mgram
   ln -s "$PWD/skills/mgram" ~/.claude/skills/mgram

A copy works as well, but does not follow updates.

