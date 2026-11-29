BUILD := _build
EXAMPLES := $(wildcard examples/*/*.mgram)
PNGS := $(patsubst examples/%.mgram,$(BUILD)/examples/%.png,$(EXAMPLES))
SHOWCASE := \
	sequence/measurement_upload \
	dfd/sensor_to_cloud \
	gantt/duty_cycle \
	packet/tcp \
	hydraulic/wp_fbh_tww

.PHONY: help test lint golden html pdf docs png showcase dist release-check clean

help:
	@echo "make test           run the tests"
	@echo "make lint           run the linter (ruff)"
	@echo "make golden         rewrite the golden SVG files in tests/golden/"
	@echo "make html           build the showcase to docs/_build/html"
	@echo "make pdf            build the showcase as PDF to docs/_build/latex (needs LaTeX)"
	@echo "make docs           serve the showcase on http://localhost:8000, rebuild on change"
	@echo "make png            render each example to $(BUILD)/examples/ as PNG"
	@echo "make showcase       render the README showcase PNGs to docs/showcase/"
	@echo "make dist           build wheel & sdist, check metadata, smoke-test wheel"
	@echo "make release-check  verify clean tree, lint, tests, docs and dist"
	@echo "make clean          remove the build output"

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

showcase:
	@mkdir -p docs/showcase
	@for s in $(SHOWCASE); do \
		out="docs/showcase/$$(printf '%s' "$$s" | tr / -).png"; \
		uv run mgram render "examples/$$s.mgram" --theme docs/theme.toml --png "$$out"; \
	done

dist:
	rm -rf dist
	uv build
	uvx twine check --strict dist/*
	uv run --isolated --no-project --with dist/*.whl mgram types > /dev/null
	uv run --isolated --no-project --with dist/*.whl mgram render examples/sequence/measurement_upload.mgram > /dev/null

release-check:
	@test -z "$$(git status --porcelain)" || { echo "Working tree is not clean"; git status -s; exit 1; }
	$(MAKE) lint test html dist

clean:
	rm -rf $(BUILD) docs/_build dist
