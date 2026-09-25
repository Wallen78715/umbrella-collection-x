"""RUN PRODUCT CODE WITH BOUNDED RESOURCES (FR-T1-036, hardening H18).

Before this, a product's output was captured whole into the builder's memory: one product printing 200 MB cost the
builder ~572 MB, so a noisier one could take Track 1 down. Now every child's output goes to temporary files and only
the last `keep_bytes` are read back (probe markers and test summaries come last); each child also runs with an
address-space limit and a file-size limit, so it cannot exhaust memory or fill the disk. Timeouts are unchanged:
subprocess.TimeoutExpired still propagates to the caller.
"""
import os
import subprocess
import tempfile
import types

try:
    import resource
except ImportError:                                  # not POSIX: output is still bounded, rlimits are not available
    resource = None

LIMITS = {"as_bytes": 4 << 30, "fsize_bytes": 1 << 30, "keep_bytes": 1 << 20}


def _limiter(limits):
    def apply():
        resource.setrlimit(resource.RLIMIT_AS, (limits["as_bytes"], limits["as_bytes"]))
        resource.setrlimit(resource.RLIMIT_FSIZE, (limits["fsize_bytes"], limits["fsize_bytes"]))
    return apply if resource is not None else None       # the resource module exists only on POSIX systems


def _tail(f, keep):
    size = f.seek(0, os.SEEK_END)
    f.seek(max(0, size - keep))
    return f.read().decode("utf-8", errors="replace"), size


def run_limited(cmd, cwd, env, timeout, shell=False, limits=None):
    limits = dict(LIMITS, **(limits or {}))
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.run(cmd, cwd=cwd, env=env, shell=shell, stdout=out, stderr=err, timeout=timeout,
                           preexec_fn=_limiter(limits))
        so, so_n = _tail(out, limits["keep_bytes"])
        se, se_n = _tail(err, limits["keep_bytes"])
    return types.SimpleNamespace(returncode=p.returncode, stdout=so, stderr=se, stdoutBytes=so_n, stderrBytes=se_n,
                                 truncated=so_n > limits["keep_bytes"] or se_n > limits["keep_bytes"])
