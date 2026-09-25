"""Synthetic fixtures: tiny real git repositories, bundles and archives built at test time (nothing from the estate)."""
import hashlib
import os
import subprocess
import zipfile

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
           GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
           GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")    # fixed dates: fixture bytes (and fuzz runs) are reproducible


def sh(cwd, *args):
    return subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True, check=True).stdout.strip()


def make_repo(root, files=None, tag=None):
    os.makedirs(root, exist_ok=True)
    sh(root, "git", "init", "-q", "-b", "main")
    for rel, text in (files or {"README.md": "hello\n"}).items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
    sh(root, "git", "add", "-A")
    sh(root, "git", "commit", "-q", "-m", "c1")
    if tag:
        sh(root, "git", "tag", "-a", tag, "-m", "frozen " + tag)
    return {"commit": sh(root, "git", "rev-parse", "HEAD"), "tree": sh(root, "git", "rev-parse", "HEAD^{tree}")}


def make_bundle(repo, out):
    sh(repo, "git", "bundle", "create", "-q", out, "--all")
    return out


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def make_zip(out, members):
    """members: {arcname: path_or_bytes}"""
    with zipfile.ZipFile(out, "w") as z:
        for name, src in members.items():
            if isinstance(src, bytes):
                z.writestr(name, src)
            else:
                z.write(src, name)
    return out
