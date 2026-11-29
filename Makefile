BUILD := _build
EXAMPLES := $(wildcard examples/*/*.mgram)
PNGS := $(patsubst examples/%.mgram,$(BUILD)/examples/%.png,$(EXAMPLES))

.PHONY: help test lint golden html pdf docs png clean

help:
	@echo "make test      run the tests"
	@echo "make lint      run the linter (ruff)"
	@echo "make golden    rewrite the golden SVG files in tests/golden/"
	@echo "make html      build the showcase to docs/_build/html"
	@echo "make pdf       build the showcase as PDF to docs/_build/latex (needs LaTeX)"
	@echo "make docs      serve the showcase on http://localhost:8000, rebuild on change"
	@echo "make png       render each example to $(BUILD)/examples/ as PNG"
	@echo "make clean     remove the build output"

test:
	uv run pytest

lint:
	uv run ruff check src tests docs/conf.py

golden:
	uv run pytest --update-golden

html:
	uv run sphinx-build -W -b html docs docs/_build/html

pdf:
	uv run sphinx-build -M latexpdf docs docs/_build -W

docs:
	uv run sphinx-autobuild --watch examples --watch src docs docs/_build/html

png: $(PNGS)

$(BUILD)/examples/%.png: examples/%.mgram
	@mkdir -p $(dir $@)
	uv run mgram render $< --png $@

clean:
	rm -rf $(BUILD) docs/_build
