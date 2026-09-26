"""Minimal harness for the vendored Track-2 kernel batteries (the Track-2 harness also built frozen-system rigs the
kernel batteries never use). It puts the vendored root first on the path and exposes F = umbrella.founder."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella import founder as F  # noqa: E402,F401
