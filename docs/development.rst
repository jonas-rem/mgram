Development
===========

Clone the repository and install the development dependencies with ``uv``:

.. code-block:: sh

   uv sync

``make`` lists the build and test targets:

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Command
     - Effect
   * - ``make test``
     - Run the tests; they also build the showcase.
   * - ``make lint``
     - Run the linter (``ruff``).
   * - ``make golden``
     - Rewrite the golden SVG files in ``tests/golden/``.
   * - ``make html``
     - Build the showcase to ``docs/_build/html``.
   * - ``make pdf``
     - Build the showcase as PDF to ``docs/_build/latex``; needs LaTeX
       (``latexmk``).
   * - ``make docs``
     - Serve the showcase on ``http://localhost:8000`` and rebuild it on a
       change in ``docs/``, ``examples/`` or ``src/``.
   * - ``make png``
     - Render each example to ``_build/examples/`` as PNG.
   * - ``make showcase``
     - Render the README showcase PNG files to ``docs/showcase/``.
   * - ``make clean``
     - Remove the build output.

Review the diff of the golden files before you commit it. The showcase in
``docs/`` shows each diagram type and helps select one.

Property tests
--------------

``tests/test_properties.py`` renders random diagrams of each type with a
placer and asserts invariants: no exception, orthogonal lines that end on
their elements, a finding for each overlap or line through an element, and an
unchanged render after ``freeze``. A failure prints the source and the
command that repeats it, such as
``pytest tests/test_properties.py --fuzz 18 -k dfd-17``; ``--fuzz 1000`` runs
1000 seeds per type instead of 6. The tests run on all cores
(``pytest-xdist``, ``-n auto``); ``-n 0`` runs them in one process, which is
faster for a single case.

Pre-commit hooks
----------------

``.pre-commit-config.yaml`` runs ``ruff``, ``uv lock --check`` and ``pytest``
as pre-commit hooks. Enable them with ``pre-commit install`` (or
``uvx pre-commit install``).

Continuous integration
----------------------

The CI workflow in ``.github/workflows/ci.yml`` lints the code, runs the
tests on Python 3.11 and 3.14 and builds the showcase with ``-W``, so a
Sphinx warning fails the build. Each push to ``main`` publishes the showcase
on GitHub Pages. Before the first deployment, set Settings → Pages → Source
to "GitHub Actions" in the repository.
