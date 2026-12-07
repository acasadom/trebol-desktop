# trebol-desktop — usual development targets. Zig is the only real tool;
# these are thin conveniences.

.PHONY: build python smoke clean

PYTHON ?= python3
PYTHON_INCLUDE = $(shell $(PYTHON) -c "import sysconfig; print(sysconfig.get_paths()['include'])")
# python3.lib, which a Windows build links (ignored elsewhere)
PYTHON_LIBS = $(shell $(PYTHON) -c "import os, sys; print(os.path.join(sys.base_prefix, 'libs'))")

build: ## The trebol-desktop executable (into zig-out/bin/)
	zig build -Doptimize=ReleaseSmall

python: ## The Python extension module (into zig-out/python/)
	zig build python -Doptimize=ReleaseSmall -Dpython-include="$(PYTHON_INCLUDE)" -Dpython-libs="$(PYTHON_LIBS)"

smoke: python ## The end-to-end check: a window driven by a script, answered by Python
	$(PYTHON) tests/smoke.py

clean:
	rm -rf zig-out .zig-cache
