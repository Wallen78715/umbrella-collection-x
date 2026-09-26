#!/usr/bin/env python3
"""TIME MACHINE from the command line, over this repository's preserved history.
    python3 scripts/when.py believed 2026-09-26T10:00:00Z CAPTAIN_MIND
    python3 scripts/when.py became CAPTAIN_MIND"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import time_machine as TM  # noqa: E402
a = sys.argv[1:]
print(json.dumps(TM.believed(ROOT, a[1], a[2]) if a[0] == "believed" else TM.became(ROOT, a[1]), indent=1))
