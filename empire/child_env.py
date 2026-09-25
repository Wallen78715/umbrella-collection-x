"""ENVIRONMENT FOR PRODUCT CODE (FR-T1-036, hardening H15).

Every probe, reproduction and Track-2 run executes a sovereign system's own code. That code must not inherit the
builder's environment, which may hold credentials (§080: no secrets in logs or archives; product code is untrusted
here). Children get an allow-list, a disposable HOME, and only the variables they are explicitly given.
"""
import os

ALLOWED = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "SYSTEMROOT", "COMSPEC", "PATHEXT")


def child_env(home, extra=None):
    env = {k: os.environ[k] for k in ALLOWED if k in os.environ}
    env.update(HOME=home, PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", GIT_CONFIG_NOSYSTEM="1")
    env.update(extra or {})
    return env
