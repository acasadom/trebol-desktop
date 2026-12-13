# trebol-desktop — usual development targets. Zig is the only real tool;
# these are thin conveniences.

.PHONY: build python wheel smoke test clean

PYTHON ?= python3
# Extra zig flags for the executable and the Python module, e.g. -Dtarget=aarch64-macos.11.0 to ask for an older macOS
ZIG_FLAGS ?=
PYTHON_INCLUDE = $(shell $(PYTHON) -c "import sysconfig; print(sysconfig.get_paths()['include'])")
# python3.lib, which a Windows build links (ignored elsewhere)
PYTHON_LIBS = $(shell $(PYTHON) -c "import os, sys; print(os.path.join(sys.base_prefix, 'libs'))")

build: ## The trebol-desktop executable (into zig-out/bin/)
	zig build $(ZIG_FLAGS) -Doptimize=ReleaseSmall

python: ## The Python extension module (into zig-out/python/)
	zig build python $(ZIG_FLAGS) -Doptimize=ReleaseSmall -Dpython-include="$(PYTHON_INCLUDE)" -Dpython-libs="$(PYTHON_LIBS)"

wheel: python ## The trebol-desktop wheel for this machine and the pure-Python trebol-designer wheel (into dist/)
	$(PYTHON) tools/build_wheel.py --native "$$(ls zig-out/python/_native.* | head -1)"
	designer/sync-app.sh
	cd designer && $(PYTHON) -m pip wheel --no-deps -w ../dist .

smoke: build python ## The end-to-end checks: a window driven by a script, answered by Python; the app's origin; packs
	$(PYTHON) tests/smoke.py
	zig-out/bin/trebol-desktop pack examples/hello zig-out/hello.pack
	TREBOL_SMOKE_APP=zig-out/hello.pack $(PYTHON) tests/smoke.py
	$(PYTHON) tests/origin.py
	$(PYTHON) tests/asgi.py
	$(PYTHON) tests/bridge.py
	$(PYTHON) tests/stdio.py
	cd node && npm test
	$(PYTHON) tests/download.py
	$(PYTHON) tests/server.py
	$(PYTHON) tests/packed.py
	$(PYTHON) designer/tests/test_files.py
	$(PYTHON) designer/tests/window.py

test: ## The unit tests (no window)
	zig build test

clean:
	rm -rf zig-out .zig-cache
