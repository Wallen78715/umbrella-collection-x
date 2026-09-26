#!/usr/bin/env python3
"""FOUNDER COMMAND CENTER 2.0:  python3 scripts/ask.py "what broke" [--system X] [--runtime PATH]"""
import argparse, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import command_center  # noqa: E402
from empire.state import build_state  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("question"); ap.add_argument("--system"); ap.add_argument("--runtime")
a = ap.parse_args()
print(json.dumps(command_center.ask(ROOT, build_state(ROOT), a.question, runtime=a.runtime, system=a.system), indent=1, default=str))
