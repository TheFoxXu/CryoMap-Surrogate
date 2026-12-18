PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python)
.PHONY: web rebuild test

web:
	$(PYTHON) -m cryocooler.viewer

rebuild:
	$(PYTHON) scripts/run_pipeline.py
	$(PYTHON) scripts/plot_loadmap.py
	$(PYTHON) scripts/plot_loadmap.py --stage1-cubic
	$(PYTHON) scripts/build_interactive_loadmap.py
	$(PYTHON) new_maps/build_maps.py --studies-only
	$(PYTHON) scripts/build_cryocooler_modules.py
	$(MAKE) web

test:
	$(PYTHON) -m pytest -q
