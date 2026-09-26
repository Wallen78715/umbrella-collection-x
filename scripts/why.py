#!/usr/bin/env python3
"""'Why do we believe this?'   python3 scripts/why.py CLAIM_ID      (e.g. connection:CAPTAIN_MIND, admission:MIND)"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import knowledge  # noqa: E402
from empire.state import build_state  # noqa: E402
print(json.dumps(knowledge.why(build_state(ROOT), sys.argv[1]), indent=1, default=str))
