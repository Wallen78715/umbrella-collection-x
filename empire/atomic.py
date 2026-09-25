"""ATOMIC WRITES FOR EVIDENCE AND STATE (FR-T1-036, hardening H16).

A crash (or a failure to serialise) in the middle of writing evidence must never leave a truncated or half-new file.
Content is fully produced first, written to a temporary file in the same directory, flushed to disk, and renamed over
the target in one step. On any failure the temporary file is removed and the old file is untouched.
"""
import json
import os
import tempfile


def write_text(path, text):
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".partial", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json(path, obj):
    text = json.dumps(obj, indent=1, sort_keys=True) + "\n"      # serialised BEFORE any file is touched
    write_text(path, text)
