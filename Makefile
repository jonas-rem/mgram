BUILD := _build
EXAMPLES := $(wildcard examples/*/*.mgram)
PNGS := $(patsubst examples/%.mgram,$(BUILD)/examples/%.png,$(EXAMPLES))

.PHONY: help test golden docs serve examples clean

help:
	@echo "make test      run the tests"
	@echo "make golden    rewrite the golden SVG files in tests/golden/"
	@echo "make docs      build the showcase to docs/_build/html"
	@echo "make serve     build the showcase and serve it on http://localhost:8000"
	@echo "make examples  render each example to $(BUILD)/examples/ as PNG"
	@echo "make clean     remove the build output"

test:
	uv run pytest

golden:
	uv run pytest --update-golden

docs:
	uv run sphinx-build -W -b html docs docs/_build/html

serve: docs
	uv run python -m http.server 8000 -d docs/_build/html

examples: $(PNGS)

$(BUILD)/examples/%.png: examples/%.mgram
	@mkdir -p $(dir $@)
	uv run multigram render $< --png $@

clean:
	rm -rf $(BUILD) docs/_build
