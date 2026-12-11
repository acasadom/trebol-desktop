# trebol-desktop — usual development targets. Zig is the only real tool;
# these are thin conveniences.

.PHONY: build python smoke test clean

PYTHON ?= python3
PYTHON_INCLUDE = $(shell $(PYTHON) -c "import sysconfig; print(sysconfig.get_paths()['include'])")
# python3.lib, which a Windows build links (ignored elsewhere)
PYTHON_LIBS = $(shell $(PYTHON) -c "import os, sys; print(os.path.join(sys.base_prefix, 'libs'))")

build: ## The trebol-desktop executable (into zig-out/bin/)
	zig build -Doptimize=ReleaseSmall

python: ## The Python extension module (into zig-out/python/)
	zig build python -Doptimize=ReleaseSmall -Dpython-include="$(PYTHON_INCLUDE)" -Dpython-libs="$(PYTHON_LIBS)"

smoke: build python ## The end-to-end checks: a window driven by a script, answered by Python; the app's origin; packs
	$(PYTHON) tests/smoke.py
	zig-out/bin/trebol-desktop pack examples/hello zig-out/hello.pack
	TREBOL_SMOKE_APP=zig-out/hello.pack $(PYTHON) tests/smoke.py
	$(PYTHON) tests/origin.py
	$(PYTHON) tests/asgi.py
	$(PYTHON) tests/download.py
	$(PYTHON) tests/server.py
	$(PYTHON) tests/packed.py
	$(PYTHON) designer/tests/test_files.py
	$(PYTHON) designer/tests/window.py

test: ## The unit tests (no window)
	zig build test

clean:
	rm -rf zig-out .zig-cache
