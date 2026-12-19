"""Every classifier of the wheel must be on PyPI's list: PyPI answers 400 to one that is not,
and `twine check` does not look. Needs `pip install trove-classifiers`."""
import os
import sys

import trove_classifiers

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import build_wheel

bad = [c for c in build_wheel.CLASSIFIERS if c not in trove_classifiers.classifiers]
if bad:
    sys.exit("not a PyPI classifier: " + "; ".join(bad))
print("classifiers OK")
