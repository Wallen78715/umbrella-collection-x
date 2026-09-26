"""Raw git repositories carried as plain files inside archives (the CyberKidz freeze zip; the Lion Empire Core
handoff's full-repo tars). Identity by content (FR-T1-020): a commit or tree id IS its content.

A .git directory from an archive is HOSTILE INPUT: its config can make git run programs (core.fsmonitor, a hooks
path, aliases) and its hooks/ are executables. So only the content-addressed parts are taken - objects/**, refs/**,
packed-refs, HEAD, shallow - and placed into a FRESHLY INITIALISED bare repository with Track 1's own config; the
archive's config, hooks, info, logs, index, modules and worktrees are never copied. Git runs with system and global
config disabled and hooks pointed nowhere. A bundle is then DERIVED from the reconstruction (single-threaded, so the
same objects give the same bytes) and inspected like any bundle, marked with its carrier and root. It has no hash of
its own: it is authenticated, if at all, only through the archive that carries it (see intake._hash_stage).
"""
import os
import re
import shutil
import subprocess
import tempfile

ALLOWED = re.compile(r"^(HEAD|packed-refs|shallow|refs/[A-Za-z0-9._/@+-]+|objects/[0-9a-f]{2}/[0-9a-f]{38}|"
                     r"objects/pack/pack-[0-9a-f]{40,64}\.(pack|idx|rev)|objects/info/packs)$")


def split_git_path(name):
    """('cyberkidz/.git', 'objects/pack/pack-x.pack') for a member inside a .git directory, else (None, None)."""
    n = name.replace("\\", "/")
    if n.startswith(".git/"):
        return ".git", n[5:]
    i = n.find("/.git/")
    if i < 0:
        return None, None
    return n[:i + 5], n[i + 6:]


def wanted(name):
    root, rel = split_git_path(name)
    return bool(root) and bool(rel) and ".." not in rel.split("/") and bool(ALLOWED.match(rel))


def _env(home):
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}


def _git(repo, home, *args, timeout=300):
    return subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false",
                           "-c", "pack.threads=1", "--git-dir", repo, *args],
                          env=_env(home), capture_output=True, text=True, timeout=timeout)


def reconstruct(root, parts, workdir):
    """parts: {relative path inside .git: file on disk}. Returns (derived bundle path or None, facts)."""
    d = tempfile.mkdtemp(prefix="rawgit-", dir=workdir)
    repo = os.path.join(d, "repo.git")
    facts = {"gitRoot": root, "partsTaken": len(parts), "neverCopied": "config, hooks, info, logs, index, modules, worktrees"}
    try:
        subprocess.run(["git", "init", "--bare", "-q", repo], env=_env(d), check=True, capture_output=True, timeout=60)
        for rel, src in sorted(parts.items()):
            dst = os.path.realpath(os.path.join(repo, rel))
            if not dst.startswith(os.path.realpath(repo) + os.sep):
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)                          # a plain copy of bytes: never a link, never executable
        refs = _git(repo, d, "for-each-ref", "--format=%(refname)").stdout.split()
        facts["refs"] = len(refs)
        if not refs:
            facts["error"] = "no refs in the carried repository"
            return None, facts
        fsck = _git(repo, d, "fsck", "--strict", "--no-dangling", "--no-progress")
        facts["fsck"] = "OK" if fsck.returncode == 0 else ("FAILED: " + (fsck.stderr or fsck.stdout).strip()[:200])
        if fsck.returncode != 0:
            return None, facts
        out = os.path.join(d, "derived.bundle")
        b = _git(repo, d, "bundle", "create", out, "--all")
        if b.returncode != 0 or not os.path.exists(out):
            facts["error"] = "bundle derivation failed: " + b.stderr.strip()[:160]
            return None, facts
        return out, facts
    except (subprocess.SubprocessError, OSError) as e:
        facts["error"] = "reconstruction failed: %s" % str(e)[:160]
        return None, facts
