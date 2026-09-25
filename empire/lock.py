"""ONE WRITER (§006) and NO CREDIT AGAINST MOVING SOURCE.

WriterLock: an exclusive lock file (O_EXCL) naming holder, pid, host and the HEAD it was taken at. A lock whose pid is
dead on this host is STALE and may be broken, and breaking it is recorded; a live foreign lock is never broken.

SourceGuard: snapshots HEAD, tree, and the full porcelain status (including untracked files) before and after a piece
of work. Any movement voids the evidence produced in between.
"""
import json
import os
import socket
import subprocess
import time

LOCK_NAME = ".track1-writer.lock"


class LockHeld(Exception):
    pass


class SourceMoved(Exception):
    pass


def _git(root, *args):
    return subprocess.run(("git",) + args, cwd=root, capture_output=True, text=True).stdout.strip()


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class WriterLock:
    def __init__(self, root, holder):
        self.root, self.holder, self.path = root, holder, os.path.join(root, LOCK_NAME)
        self.broken_stale = None

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except (ValueError, OSError):
            return {"corrupt": True}

    def is_stale(self, info):
        if info is None:
            return False
        if info.get("corrupt"):
            return False            # an unreadable lock is never assumed stale: a human must look
        return info.get("host") == socket.gethostname() and not _pid_alive(int(info.get("pid", -1)))

    def acquire(self):
        info = {"holder": self.holder, "pid": os.getpid(), "host": socket.gethostname(),
                "head": _git(self.root, "rev-parse", "HEAD") or None, "acquiredAt": time.time()}
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                current = self.read()
                if self.is_stale(current):
                    self.broken_stale = current
                    os.remove(self.path)
                    continue
                raise LockHeld("writer lock held: %s" % (current,))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(info, f)
            return info
        raise LockHeld("could not acquire writer lock")

    def release(self):
        current = self.read()
        if current and current.get("pid") == os.getpid() and current.get("holder") == self.holder:
            os.remove(self.path)
            return True
        return False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


def snapshot(root):
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--ignored=no"], cwd=root,
                            capture_output=True, text=True).stdout
    status = "\n".join(ln for ln in status.splitlines() if not ln.endswith(LOCK_NAME))
    return {"head": _git(root, "rev-parse", "HEAD"), "tree": _git(root, "rev-parse", "HEAD^{tree}"),
            "status": status}


class SourceGuard:
    """with SourceGuard(root): ... raises SourceMoved on exit if anything moved while the work ran."""

    def __init__(self, root, require_clean=True, may_write=()):
        # may_write: paths the PRODUCT ITSELF declares its run may modify (e.g. Lion Beat's own gate evidence file);
        # HEAD, the tree and every other path must still be unchanged
        self.root, self.require_clean, self.may_write = root, require_clean, tuple(may_write)
        self.before = self.after = None

    def _declared(self, path):
        """Exact path, a folder ending in '/', or an fnmatch pattern - each declared by the PRODUCT (its own code/docs)."""
        import fnmatch
        for d in self.may_write:
            if path == d or (d.endswith("/") and path.startswith(d)) or (any(c in d for c in "*?[") and fnmatch.fnmatch(path, d)):
                return True
        return False

    def _filtered(self, snap):
        if not self.may_write:
            return snap
        lines = [ln for ln in (snap.get("status") or "").splitlines() if not self._declared(ln[3:].strip())]
        return dict(snap, status="\n".join(lines))

    def __enter__(self):
        self.before = snapshot(self.root)
        if self.require_clean and self.before["status"]:
            raise SourceMoved("worktree not clean before the run:\n" + self.before["status"][:500])
        return self

    def __exit__(self, exc_type, exc, tb):
        self.after = snapshot(self.root)
        if self._filtered(self.after) != self._filtered(self.before):
            if exc_type is None:
                raise SourceMoved("source moved during the run: before=%s after=%s" % (self.before, self.after))
        return False


def hold_writer(root, holder):
    """For writing scripts: acquire the Track-1 writer lock or exit with a clear refusal (FAIL-006)."""
    import sys
    lk = WriterLock(root, holder)
    try:
        lk.acquire()
    except LockHeld as e:
        sys.stderr.write("REFUSED: another writer holds the Track-1 lock: %s\n" % e)
        raise SystemExit(3)
    return lk


def foreign_lock(root):
    """A live lock held by some other process means evidence produced now could be against moving source."""
    lk = WriterLock(root, "battery")
    info = lk.read()
    if info is None or lk.is_stale(info):
        return None
    return info if info.get("corrupt") or info.get("pid") != os.getpid() else None
