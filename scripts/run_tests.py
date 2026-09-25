#!/usr/bin/env python3
"""Run the Track-1 suite with resource hygiene enforced.

ResourceWarning from a garbage-collected file is 'unraisable': it prints and is otherwise ignored, so '-W error' alone
does not fail a run (measured: FAIL-003). This runner hooks sys.unraisablehook, collects every such warning, forces a
collection at the end, and fails the run if any file or socket was left open.
"""
import gc
import sys
import unittest
import warnings

leaks = []


def hook(u):
    if isinstance(u.exc_value, ResourceWarning) or u.exc_type is ResourceWarning:
        leaks.append(str(u.exc_value))
    else:
        sys.__unraisablehook__(u)


def main():
    sys.unraisablehook = hook
    warnings.simplefilter("error", ResourceWarning)
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    gc.collect()
    if leaks:
        sys.stderr.write("UNCLOSED RESOURCES: %d\n%s\n" % (len(leaks), "\n".join(leaks[:5])))
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
