"""ARTIFACT INTAKE PIPELINE (§060, §062).

RECEIVED -> HASH_VERIFIED -> STRUCTURE_VERIFIED -> IDENTITY_VERIFIED -> CLASSIFIED -> REGISTERED
-> ELIGIBLE_FOR_ONBOARDING

A package never advances because it opens. Each stage needs its own machine check; the first failed check stops the
package at the last stage it earned, and the reason is recorded. Archives are read member by member into
hash-named files: member paths are never used as filesystem paths (no traversal, no overwrite).
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import lzma
import tarfile
import zipfile
import zlib
from . import rawgit

STAGES = ("RECEIVED", "HASH_VERIFIED", "STRUCTURE_VERIFIED", "IDENTITY_VERIFIED", "CLASSIFIED", "REGISTERED",
          "ELIGIBLE_FOR_ONBOARDING")
MAX_DEPTH = 6                      # archive -> product zip -> handoff zip -> source zip -> bundle, with room to spare
MAX_MEMBERS = 50000                 # archive-bomb limits: refused, never silently truncated
MAX_MEMBER_BYTES = 4 << 30
MAX_ARCHIVE_BYTES = 32 << 30
MAX_RATIO = 250                     # declared uncompressed / compressed, for members over RATIO_MIN_BYTES
RATIO_MIN_BYTES = 64 << 20
DOC_EXT = (".md", ".txt", ".pdf", ".docx", ".doc", ".rtf", ".html", ".htm", ".json", ".csv", ".xlsx", ".pptx", ".yaml",
           ".yml", ".toml")
MEDIA_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp4", ".mov", ".wav", ".mp3", ".fbx", ".glb", ".gltf",
             ".blend", ".psd", ".tif", ".tiff", ".exr", ".obj", ".usdz")
TAR_EXT = (".tar.gz", ".tgz", ".tar", ".tar.bz2", ".tar.xz")
PACKAGE_EXT = (".zip", ".bundle") + TAR_EXT                 # members taken in and inspected recursively


def is_package(name):
    return name.lower().endswith(PACKAGE_EXT)


def is_checksum_name(name):
    """.sha256 sidecars and SHA256SUMS-style lists (the Master Archive ships SHA256SUMS.txt covering every file)."""
    base = os.path.basename(name).lower()
    return base.endswith((".sha256", ".sha256sum")) or base in ("sha256sums", "sha256sums.txt")


SIDECAR = re.compile(r"^([0-9a-f]{64})\s+\*?(.+?)\s*$")


class IntakeError(Exception):
    pass


READ_ERRORS = (zipfile.BadZipFile, NotImplementedError, ValueError, OSError, EOFError, RuntimeError, zlib.error,
               lzma.LZMAError, IntakeError)


def open_zip_or_none(path):
    """For helper scans over many uploads: a malformed archive is skipped (intake records why), never fatal."""
    try:
        return zipfile.ZipFile(path) if zipfile.is_zipfile(path) else None
    except (zipfile.BadZipFile, NotImplementedError, ValueError, OSError, EOFError, RuntimeError, zlib.error):
        return None


def resolve_ref(root, ref):
    """The exact commit a ref names in a fresh clone: tried as given, then as the clone's remote-tracking branch.
    Checking out the COMMIT (not the name) avoids git's branch-creation guesswork for branch-named candidates."""
    for cand in (ref, "origin/" + ref, "refs/remotes/origin/" + ref):
        p = subprocess.run(["git", "rev-parse", "--verify", "--quiet", cand + "^{commit}"], cwd=root, capture_output=True, text=True)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
    raise IntakeError("ref not found in the bundle: %s" % ref)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args, cwd=None, check=True):
    r = subprocess.run(("git",) + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1"))   # hardening H7
    if check and r.returncode != 0:
        raise IntakeError("git %s failed: %s" % (" ".join(args), r.stderr.strip()[:300]))
    return r.stdout.strip()


def unsafe_member(name):
    return name.startswith("/") or name.startswith("\\") or ".." in name.replace("\\", "/").split("/") or ":" in name


# --------------------------------------------------------------------------------------------------- git bundles
def bundle_prerequisites(path):
    """Prerequisite commits from the bundle header ('-<oid> ...' lines before the first blank line)."""
    out = []
    with open(path, "rb") as f:
        f.readline()                                           # '# v2 git bundle' / '# v3 git bundle'
        for _ in range(100000):
            line = f.readline()
            if not line or line in (b"\n", b"\r\n"):
                break
            if line.startswith(b"-"):
                out.append(line[1:41].decode("ascii", "replace"))
    return out


_INSPECTED = {}                                                # sha256 -> record: identical bytes are inspected once per run


def inspect_bundle(path, workdir):
    """Restore a bundle as a full mirror (every ref, not just branches) and describe it from git's own answers."""
    rec = {"kind": "GIT_BUNDLE", "sha256": sha256_file(path), "size": os.path.getsize(path)}
    try:
        heads = git("bundle", "list-heads", path)
    except IntakeError as e:
        rec["structureError"] = "not a readable git bundle: %s" % e
        return rec
    rec["heads"] = {ref: oid for oid, ref in (ln.split(" ", 1) for ln in heads.splitlines() if " " in ln)}
    prereq = bundle_prerequisites(path)
    if prereq:
        # a THIN bundle: it needs commits it does not carry, so it cannot be restored on its own (a finding, not a crash)
        rec["prerequisites"] = prereq[:20]
        rec["structureError"] = "THIN_BUNDLE: needs %d prerequisite commit(s) it does not contain; not self-contained" % len(prereq)
        return rec
    mirror = tempfile.mkdtemp(prefix="bundle-", dir=workdir)
    try:
        git("clone", "-q", "--mirror", path, mirror)
        git("bundle", "verify", path, cwd=mirror)
        fsck = subprocess.run(["git", "fsck", "--full", "--no-dangling"], cwd=mirror, capture_output=True, text=True)
        rec["fsck"] = {"ok": fsck.returncode == 0 and not fsck.stdout.strip(),
                       "output": (fsck.stdout + fsck.stderr).strip()[:500]}
        refs = git("for-each-ref", "--format=%(refname)", cwd=mirror).splitlines()
        rec["refsRestored"] = len(refs)
        rec["refsMissingAfterRestore"] = sorted(set(r for r in rec["heads"] if r != "HEAD") - set(refs))
        rec["tags"], rec["branches"] = {}, {}
        for ref in refs:
            commit = git("rev-parse", ref + "^{commit}", cwd=mirror, check=False)
            if not commit:
                continue
            entry = {"commit": commit, "tree": git("rev-parse", ref + "^{tree}", cwd=mirror)}
            if ref.startswith("refs/tags/"):
                entry["objectType"] = git("cat-file", "-t", ref, cwd=mirror)
                if entry["objectType"] == "tag":
                    entry["tagObject"] = git("rev-parse", ref, cwd=mirror)
                    entry["taggerDate"] = git("for-each-ref", "--format=%(taggerdate:iso-strict)", ref, cwd=mirror)
                    entry["subject"] = git("for-each-ref", "--format=%(contents:subject)", ref, cwd=mirror)[:200]
                rec["tags"][ref[len("refs/tags/"):]] = entry
            else:
                entry["committerDate"] = git("log", "-1", "--format=%cI", ref, cwd=mirror)
                rec["branches"][ref[len("refs/"):]] = entry
        if "HEAD" in rec["heads"]:
            rec["bundleHead"] = rec["heads"]["HEAD"]
    except IntakeError as e:
        rec["structureError"] = str(e)
    finally:
        shutil.rmtree(mirror, ignore_errors=True)
    return rec


def read_file_at(bundle_path, ref, relpath, workdir):
    """Read one file from a ref inside a bundle without checking anything out."""
    mirror = tempfile.mkdtemp(prefix="read-", dir=workdir)
    try:
        git("clone", "-q", "--mirror", bundle_path, mirror)
        return git("show", "%s:%s" % (ref, relpath), cwd=mirror)
    finally:
        shutil.rmtree(mirror, ignore_errors=True)


def list_dir_at(bundle_path, ref, relpath, workdir):
    mirror = tempfile.mkdtemp(prefix="ls-", dir=workdir)
    try:
        git("clone", "-q", "--mirror", bundle_path, mirror)
        out = git("ls-tree", "--name-only", "%s:%s" % (ref, relpath), cwd=mirror)
        return {name: git("show", "%s:%s/%s" % (ref, relpath, name), cwd=mirror) for name in out.splitlines()}
    finally:
        shutil.rmtree(mirror, ignore_errors=True)


# --------------------------------------------------------------------------------------------------- archives
def inspect_zip(path, workdir, depth=0):
    rec = {"kind": "ZIP", "sha256": sha256_file(path), "size": os.path.getsize(path), "entries": [],
           "sidecars": [], "nested": {}, "unsafeMembers": []}
    if depth > MAX_DEPTH:
        rec["structureError"] = "nesting deeper than %d" % MAX_DEPTH
        return rec
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, NotImplementedError, ValueError, OSError, EOFError, RuntimeError, zlib.error) as e:
        rec["structureError"] = "not a readable zip: %s" % str(e)[:160]                              # hardening H13
        return rec
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_MEMBERS:
            rec["structureError"] = "archive has %d members (limit %d): refused" % (len(infos), MAX_MEMBERS)
            return rec
        if sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
            rec["structureError"] = "declared uncompressed size exceeds %d bytes: refused" % MAX_ARCHIVE_BYTES
            return rec
        names = [i.filename for i in infos]
        dups = sorted({n for n in names if names.count(n) > 1})
        if dups:
            # a second member with the same name would hide the first from every by-name reader (hardening H3)
            rec["structureError"] = "ambiguous archive: duplicate member names %s" % dups[:5]
            return rec
        payload = {}
        for info in infos:
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
                rec["structureError"] = "member %s uses unsupported compression method %d" % (info.filename, info.compress_type)
                return rec
            if unsafe_member(info.filename):
                rec["unsafeMembers"].append(info.filename)
                continue
            if info.file_size > MAX_MEMBER_BYTES or (info.file_size > RATIO_MIN_BYTES and info.compress_size and
                                                     info.file_size / info.compress_size > MAX_RATIO):
                rec["structureError"] = "member %s exceeds size/ratio limits: refused" % info.filename
                return rec
            keep = is_package(info.filename) or is_checksum_name(info.filename) or rawgit.wanted(info.filename)
            h, n = hashlib.sha256(), 0
            tmp = os.path.join(workdir, "m-%d-%d" % (depth, len(payload))) if keep else None
            try:
                with zf.open(info) as src:
                    out = open(tmp, "wb") if keep else None
                    try:
                        for chunk in iter(lambda: src.read(1 << 20), b""):
                            n += len(chunk)
                            if n > info.file_size or n > MAX_MEMBER_BYTES:
                                raise IntakeError("member %s larger than declared" % info.filename)
                            h.update(chunk)
                            if out:
                                out.write(chunk)
                    finally:
                        if out:
                            out.close()
            except (zipfile.BadZipFile, IntakeError, OSError, EOFError, RuntimeError, NotImplementedError,
                    ValueError, zlib.error, lzma.LZMAError) as e:          # corrupt compressed data (hardening H5)
                rec["structureError"] = "member %s unreadable: %s" % (info.filename, str(e)[:120])
                return rec
            digest = h.hexdigest()
            low = info.filename.lower()
            kind = ("ARCHIVE" if low.endswith((".zip",) + TAR_EXT) else "GIT_BUNDLE" if low.endswith(".bundle") else
                    "CHECKSUM" if is_checksum_name(low) else "DOCUMENT" if low.endswith(DOC_EXT) else
                    "MEDIA" if low.endswith(MEDIA_EXT) else "OTHER")
            rec["entries"].append({"name": info.filename, "size": n, "sha256": digest, "kind": kind})
            if keep:
                final = os.path.join(workdir, digest + os.path.splitext(info.filename)[1])
                os.replace(tmp, final)
                payload[info.filename] = (final, digest)
            else:
                payload[info.filename] = (None, digest)
    by_base = {}
    for name, (_, digest) in payload.items():
        by_base.setdefault(os.path.basename(name), []).append((name, digest))
    for name, (path_, _) in payload.items():
        if not is_checksum_name(name):
            continue
        with open(path_, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        for line in lines:
            m = SIDECAR.match(line.strip())
            if not m:
                continue
            claimed, target = m.group(1), os.path.basename(m.group(2))
            matches = by_base.get(target, [])
            # the sidecar NAMES its target, but it is satisfied by CONTENT: any member with the claimed bytes counts
            by_content = [d for _, d in payload.values() if d == claimed]
            rec["sidecars"].append({"sidecar": name, "target": target, "claimed": claimed,
                                    "present": bool(matches) or bool(by_content),
                                    "ok": bool(by_content)})
    if rec["unsafeMembers"]:
        rec["structureError"] = "unsafe member paths refused: %s" % rec["unsafeMembers"][:5]
    for name, (path_, digest) in payload.items():
        if is_package(name):
            rec["nested"][name] = inspect_any(path_, workdir, depth + 1)
            rec["nested"][name]["_path"] = path_
            rec["nested"][name]["sha256"] = digest
    _carried_repositories(rec, payload, workdir)
    rec["documents"] = sorted((e for e in rec["entries"] if e["kind"] in ("DOCUMENT", "MEDIA", "OTHER")),
                              key=lambda e: e["name"])
    return rec


def inspect(path, workdir):
    return inspect_any(path, workdir, 0)


def inspect_any(path, workdir, depth):
    """Dispatch by CONTENT (magic bytes), never by file name. Identical bytes are inspected once per run (memoised by
    sha256 and depth): the same product zip inside an estate and again as an estate member costs one inspection."""
    import copy
    key = (os.path.abspath(workdir), sha256_file(path), depth)     # scoped to ONE run's working directory
    if key in _INSPECTED:
        return copy.deepcopy(_INSPECTED[key])
    rec = _inspect_any(path, workdir, depth)
    _INSPECTED[key] = copy.deepcopy(rec)
    return rec


def _inspect_any(path, workdir, depth):
    with open(path, "rb") as f:
        head = f.read(512)
    if head.startswith(b"PK"):
        return inspect_zip(path, workdir, depth)
    if head.startswith(b"# v2 git bundle") or head.startswith(b"# v3 git bundle"):
        return inspect_bundle(path, workdir)
    if head[:2] == b"\x1f\x8b" or head[:3] == b"BZh" or head[:6] == b"\xfd7zXZ\x00" or head[257:262] == b"ustar":
        return inspect_tar(path, workdir, depth)
    return {"kind": "UNKNOWN", "sha256": sha256_file(path), "structureError": "unrecognised format"}


def inspect_tar(path, workdir, depth=0):
    """A tar (gz/bz2/xz or plain), read in ONE forward pass: limits are enforced while streaming; links and devices
    are recorded but never followed or created; nothing is extracted by member name."""
    rec = {"kind": "TAR", "sha256": sha256_file(path), "size": os.path.getsize(path), "entries": [],
           "sidecars": [], "nested": {}, "unsafeMembers": [], "specialMembers": []}
    if depth > MAX_DEPTH:
        rec["structureError"] = "nesting deeper than %d" % MAX_DEPTH
        return rec
    payload, seen, total = {}, set(), 0
    try:
        with tarfile.open(path, "r|*") as tf:
            for m in tf:
                if m.isdir():
                    continue
                if not m.isreg():
                    rec["specialMembers"].append(m.name)            # symlink, hardlink, device: never followed
                    continue
                if m.name in seen:
                    raise IntakeError("ambiguous archive: duplicate member name %s" % m.name)
                seen.add(m.name)
                if len(seen) > MAX_MEMBERS:
                    raise IntakeError("archive has more than %d members: refused" % MAX_MEMBERS)
                total += m.size
                if m.size > MAX_MEMBER_BYTES or total > MAX_ARCHIVE_BYTES or (
                        total > RATIO_MIN_BYTES and total / max(rec["size"], 1) > MAX_RATIO):
                    raise IntakeError("member %s exceeds size/ratio limits: refused" % m.name)
                if unsafe_member(m.name):
                    rec["unsafeMembers"].append(m.name)
                    continue
                keep = is_package(m.name) or is_checksum_name(m.name) or rawgit.wanted(m.name)
                h, n = hashlib.sha256(), 0
                tmp = os.path.join(workdir, "t-%d-%d" % (depth, len(payload))) if keep else None
                src = tf.extractfile(m)
                out = open(tmp, "wb") if keep else None
                try:
                    for chunk in iter(lambda: src.read(1 << 20), b""):
                        n += len(chunk)
                        if n > m.size:
                            raise IntakeError("member %s larger than declared" % m.name)
                        h.update(chunk)
                        if out:
                            out.write(chunk)
                finally:
                    if out:
                        out.close()
                digest, low = h.hexdigest(), m.name.lower()
                kind = ("ARCHIVE" if low.endswith((".zip",) + TAR_EXT) else "GIT_BUNDLE" if low.endswith(".bundle") else
                        "CHECKSUM" if is_checksum_name(low) else "DOCUMENT" if low.endswith(DOC_EXT) else
                        "MEDIA" if low.endswith(MEDIA_EXT) else "OTHER")
                rec["entries"].append({"name": m.name, "size": n, "sha256": digest, "kind": kind})
                if keep:
                    final = os.path.join(workdir, digest + ("-tar" if low.endswith(TAR_EXT) else os.path.splitext(m.name)[1]))
                    os.replace(tmp, final)
                    payload[m.name] = (final, digest)
                else:
                    payload[m.name] = (None, digest)
    except (tarfile.TarError, IntakeError, OSError, EOFError, zlib.error, lzma.LZMAError, ValueError) as e:
        rec["structureError"] = "tar unreadable or refused: %s" % str(e)[:160]
        return rec
    by_base = {}
    for name, (_, digest) in payload.items():
        by_base.setdefault(os.path.basename(name), []).append((name, digest))
    for name, (path_, _) in payload.items():
        if not is_checksum_name(name):
            continue
        with open(path_, encoding="utf-8", errors="replace") as f:
            for line in f.read().splitlines():
                mm = SIDECAR.match(line.strip())
                if mm:
                    claimed, target = mm.group(1), os.path.basename(mm.group(2))
                    by_content = [d for _, d in payload.values() if d == claimed]
                    rec["sidecars"].append({"sidecar": name, "target": target, "claimed": claimed,
                                            "present": bool(by_base.get(target)) or bool(by_content), "ok": bool(by_content)})
    if rec["unsafeMembers"]:
        rec["structureError"] = "unsafe member paths refused: %s" % rec["unsafeMembers"][:5]
    for name, (path_, digest) in payload.items():
        if is_package(name):
            rec["nested"][name] = inspect_any(path_, workdir, depth + 1)
            rec["nested"][name]["_path"] = path_
            rec["nested"][name]["sha256"] = digest
    _carried_repositories(rec, payload, workdir)
    rec["documents"] = sorted((e for e in rec["entries"] if e["kind"] in ("DOCUMENT", "MEDIA", "OTHER")),
                              key=lambda e: e["name"])
    return rec


def _carried_repositories(rec, payload, workdir):
    """Reconstruct every raw .git directory this archive carries (rawgit: content-addressed parts only, fresh config)
    and inspect its DERIVED bundle like any bundle. It has no hash of its own; _hash_stage authenticates it, if at
    all, only through this carrier."""
    roots = {}
    for name, (path_, _) in payload.items():
        if path_ and rawgit.wanted(name):
            root, rel = rawgit.split_git_path(name)
            roots.setdefault(root, {})[rel] = path_
    for root, parts in sorted(roots.items()):
        bundle, facts = rawgit.reconstruct(root, parts, workdir)
        key = root + "#reconstructed.bundle"
        if not bundle:
            rec.setdefault("carriedRepositoryFindings", []).append(facts)
            continue
        sub = inspect_bundle(bundle, workdir)
        final = os.path.join(workdir, sub["sha256"] + ".bundle")
        os.replace(bundle, final)
        sub.update(_path=final, derived=dict(facts, carrierSha256=rec.get("sha256")))
        rec["nested"][key] = sub


def walk_payloads(rec, prefix=""):
    """Yield (location, record) for every bundle and zip inside an inspected artifact, outermost first."""
    yield prefix or "/", rec
    for name, sub in (rec.get("nested") or {}).items():
        yield from walk_payloads(sub, (prefix + "/" + name) if prefix else name)


# --------------------------------------------------------------------------------------------------- stages
def _hash_stage(rec, anchors, container_anchored=False):
    """Every git bundle in the artifact needs an external anchor that matches: a sidecar in the same archive, or an
    expectation supplied from a separately-sourced document. A mismatch anywhere FAILS; absence stops advancement."""
    problems, unanchored = [], []
    for loc, r in walk_payloads(rec):
        for sc in r.get("sidecars", []):
            if not sc["present"]:
                # an evidence manifest may list files delivered elsewhere: absent bytes verify nothing and falsify nothing,
                # so this is a recorded finding, not a failure (Master Archive, 2026-09-25); a MISMATCH still fails
                rec.setdefault("absentReferences", []).append({"at": loc, "sidecar": sc["sidecar"], "names": sc["target"]})
            elif not sc["ok"]:
                problems.append("CHECKSUM MISMATCH: %s (claimed %s)" % (sc["target"], sc["claimed"][:16]))
    good_claims = {sc["claimed"] for _, p in walk_payloads(rec) for sc in p.get("sidecars", []) if sc["ok"]}
    for sha_, exp in anchors.items():
        if exp != sha_ and sha_ in {r.get("sha256") for _, r in walk_payloads(rec)}:
            problems.append("CHECKSUM MISMATCH: %s expected %s" % (sha_[:16], exp[:16]))

    container_only = []

    def visit(node, inherited):
        # FR-T1-038: a bundle is authenticated only by its OWN independently recorded hash; a container's checksum proves
        # the container's transfer and is catalogued as a relationship (R2's downward inheritance no longer authenticates)
        own = node.get("sha256") in good_claims or anchors.get(node.get("sha256")) == node.get("sha256")
        if node.get("kind") == "GIT_BUNDLE":
            node["anchorBasis"] = "OWN_HASH" if own else "CONTAINER" if inherited else None
            if not own and not inherited:
                unanchored.append(node["sha256"][:16])
            elif not own:
                container_only.append(node["sha256"][:16])
        for sub in (node.get("nested") or {}).values():
            visit(sub, inherited or own)

    visit(rec, container_anchored)
    has_bundle = any(r.get("kind") == "GIT_BUNDLE" for _, r in walk_payloads(rec))
    if not has_bundle and anchors.get(rec.get("sha256")) != rec.get("sha256") and rec.get("sha256") not in good_claims:
        # no bundle to anchor and no anchor for the artifact itself: its bytes are recorded, not verified (hardening H4)
        (container_only if container_anchored else unanchored).append("artifact " + str(rec.get("sha256"))[:16])
    return problems, unanchored, container_only


def _identity_stage(rec, expectations):
    problems, confirmed = [], []
    bundles = {os.path.basename(loc): r for loc, r in walk_payloads(rec) if r.get("kind") == "GIT_BUNDLE"}
    if rec.get("kind") == "GIT_BUNDLE":
        bundles[""] = rec
    for exp in expectations:
        pool = list(bundles.values())          # claims are checked against every bundle's CONTENT, never scoped by name
        found = None
        for b in pool:
            if exp.get("tag") and exp["tag"] in b.get("tags", {}):
                found = b["tags"][exp["tag"]]
            elif exp.get("branch") and ("heads/" + exp["branch"]) in b.get("branches", {}):
                found = b["branches"]["heads/" + exp["branch"]]
            if found:
                break
        label = exp.get("tag") or exp.get("branch")
        if not found:
            problems.append("claimed ref %s not present" % label)
            continue
        mine = ["%s: %s is %s, claimed %s" % (label, k, found.get(k), exp[k])
                for k in ("commit", "tree", "objectType", "tagObject") if k in exp and exp[k] != found.get(k)]
        problems.extend(mine)
        if not mine:
            confirmed.append({"ref": label, "commit": found["commit"], "tree": found["tree"],
                              "source": exp.get("source", "unspecified")})
    for b in bundles.values():
        if b.get("structureError") or not b.get("fsck", {}).get("ok", False):
            problems.append("bundle not structurally sound: %s" % (b.get("structureError") or b.get("fsck")))
        if b.get("refsMissingAfterRestore"):
            problems.append("refs lost on restore: %s" % b["refsMissingAfterRestore"][:5])
    return problems, confirmed


def run_intake(path, workdir, anchors=None, expectations=None, classification=None, register=False,
               container_anchored=False):
    """Advance an artifact through the stages. Returns a record; never raises for a bad artifact (that is data)."""
    anchors, expectations = anchors or {}, expectations or []
    rec = {"artifact": os.path.basename(path), "stagesPassed": ["RECEIVED"], "stoppedAt": None, "problems": [],
           "notes": []}
    art = inspect(path, workdir)
    rec["sha256"], rec["inspection"] = art["sha256"], art

    def stop(stage, problems):
        rec["stoppedAt"], rec["problems"] = stage, problems
        return rec

    hash_problems, unanchored, container_only = _hash_stage(art, anchors, container_anchored)
    if hash_problems:
        return stop("HASH_VERIFIED", hash_problems)
    if unanchored:
        rec["notes"].append("hash recorded but UNANCHORED (no independent checksum): %s" % unanchored)
        rec["hashState"] = "RECORDED_UNANCHORED"
    elif container_only:
        rec["notes"].append("anchored ONLY through a container checksum (FR-T1-038: own hash not recorded): %s" % container_only)
        rec["hashState"] = "CONTAINER_ANCHORED"
    else:
        rec["hashState"] = "VERIFIED_AGAINST_ANCHOR"
    rec["stagesPassed"].append("HASH_VERIFIED" if rec["hashState"] == "VERIFIED_AGAINST_ANCHOR" else "HASH_RECORDED")

    structure = [("%s: %s" % (loc, r["structureError"])) for loc, r in walk_payloads(art) if r.get("structureError")]
    if structure:
        return stop("STRUCTURE_VERIFIED", structure)
    rec["stagesPassed"].append("STRUCTURE_VERIFIED")

    id_problems, confirmed = _identity_stage(art, expectations)
    rec["identityConfirmed"] = confirmed
    if id_problems:
        return stop("IDENTITY_VERIFIED", id_problems)
    if not expectations:
        rec["notes"].append("no identity claim to check against: identity is OBSERVED, not confirmed")
    rec["stagesPassed"].append("IDENTITY_VERIFIED" if expectations else "IDENTITY_OBSERVED")

    if not classification:
        return stop("CLASSIFIED", ["no classification supplied"])
    rec["classification"] = classification
    rec["stagesPassed"].append("CLASSIFIED")
    if not register:
        return stop("REGISTERED", ["not registered"])
    rec["stagesPassed"].append("REGISTERED")
    blockers = []
    if rec["hashState"] != "VERIFIED_AGAINST_ANCHOR":
        blockers.append("no independent checksum anchor")
    if rec["hashState"] == "CONTAINER_ANCHORED":
        blockers.append("authenticated only through a container checksum; its own hash is not recorded (FR-T1-038)")
    if not expectations:
        blockers.append("no identity claim confirmed")
    if classification.get("class") in ("DUPLICATE", "SUPERSEDED", "HISTORICAL"):
        blockers.append("class %s is preserved, not onboarded" % classification["class"])
    if classification.get("class") == "TRACK1_SELF":
        blockers.append("Track 1's own repository: restored from, never onboarded as a product")
    if classification.get("class") == "TRACK2_REFERENCE":
        blockers.append("Track-2 material goes through the TRACK2_INTAKE lane, never product onboarding")
    if blockers:
        rec["stoppedAt"], rec["eligibilityBlockers"] = "ELIGIBLE_FOR_ONBOARDING", blockers
        return rec
    rec["stagesPassed"].append("ELIGIBLE_FOR_ONBOARDING")
    return rec


def strip_paths(rec):
    """Remove container-local scratch paths so a record is portable and deterministic."""
    if isinstance(rec, dict):
        return {k: strip_paths(v) for k, v in rec.items() if k != "_path"}
    if isinstance(rec, list):
        return [strip_paths(v) for v in rec]
    return rec


def confirm_duplicate(rec, original_sha256):
    """A DUPLICATE classification is believed only if the original's exact bytes are a payload of this artifact."""
    inner = {r["sha256"] for _, r in walk_payloads(rec["inspection"])}
    return original_sha256 in inner


def read_anchor_file(path):
    """A standalone checksum file: '<sha256>  <name>' per line. Returns its own hash and every well-formed claim."""
    claims = []
    with open(path, "rb") as f:
        raw = f.read(1 << 20)
    # Windows PowerShell 5 '>' writes UTF-16 with a byte-order mark; everything else is UTF-8 (with or without BOM)
    text = (raw.decode("utf-16", errors="replace") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")     # hardening H6
            else raw.decode("utf-8-sig", errors="replace"))
    if True:
        for ln in text.splitlines():
            line = ln.strip()
            m = SIDECAR.match(line.lower()) if re.match(r"^[0-9A-Fa-f]{64}\s", line) else None
            if m:
                claims.append({"sha256": m.group(1), "name": os.path.basename(line[64:].strip().lstrip("*"))})
                continue
            ps = re.match(r"^SHA256\s+([0-9A-Fa-f]{64})(\s|$)", line)          # PowerShell Get-FileHash table row
            if ps:
                claims.append({"sha256": ps.group(1).lower(), "name": None})
                continue
            bare = line.replace(" ", "")
            # Windows certutil / PowerShell: a bare hash line (any case, maybe spaced); matching is by CONTENT, not name
            if re.fullmatch(r"[0-9A-Fa-f]{64}", bare) and (len(line) == 64 or re.fullmatch(r"(?:[0-9A-Fa-f]{2} ){31}[0-9A-Fa-f]{2}", line)):
                claims.append({"sha256": bare.lower(), "name": None})
    return {"file": os.path.basename(path), "sha256": sha256_file(path), "claims": claims}


def match_anchors(anchor_files, upload_shas):
    """upload_shas: {upload_name: sha256}. Matching is by CONTENT; a name match is recorded, never required, and a
    claim that matches nothing is reported as unmatched (it anchors nothing)."""
    by_sha = {}
    for n, h in upload_shas.items():
        by_sha.setdefault(h, []).append(n)
    out = []
    for af in anchor_files:
        for c in af["claims"]:
            hits = sorted(by_sha.get(c["sha256"], []))
            out.append(dict(c, anchorFile=af["file"], anchorFileSha256=af["sha256"], matchedUploads=hits,
                            nameMatches=c["name"] in hits))
    return out, [x for x in out if not x["matchedUploads"]]


def collapse_duplicates(records):
    """FR-T1-020: duplicates collapse by CONTENT HASH, not name. records: {name: intake record}.

    IDENTICAL  same bytes as another upload (one canonical per group; the choice among identical bytes is arbitrary
               but deterministic, and nothing about trust depends on it)
    WRAPPER    an archive whose only non-checksum payload is another upload's exact bytes
    CONTAINS   an archive that holds another upload plus more content: NOT a duplicate (recorded as lineage)
    """
    by_sha = {}
    for n in sorted(records):
        by_sha.setdefault(records[n]["sha256"], []).append(n)
    canon = {n: names[0] for names in by_sha.values() for n in names}
    out = {}
    for names in by_sha.values():
        for n in names[1:]:
            out[n] = {"class": "DUPLICATE", "relation": "IDENTICAL", "canonical": names[0],
                      "canonicalSha256": records[n]["sha256"]}
    for n in sorted(records):
        if n in out:
            continue
        top = [e for e in records[n].get("inspection", {}).get("entries", []) if e.get("kind") != "CHECKSUM"]
        hits = [e for e in top if e["sha256"] in by_sha and e["sha256"] != records[n]["sha256"]]
        if hits and len(top) == len(hits) and len({e["sha256"] for e in hits}) == 1:
            target = canon[by_sha[hits[0]["sha256"]][0]]
            out[n] = {"class": "DUPLICATE", "relation": "WRAPPER", "canonical": target,
                      "canonicalSha256": hits[0]["sha256"]}
            for m in by_sha[records[n]["sha256"]][1:]:
                out[m] = dict(out[n])
        elif hits:
            out[n] = {"relation": "CONTAINS", "contains": sorted({canon[by_sha[e["sha256"]][0]] for e in hits})}
    return out


PARTS_FORMAT = "track1-parts/1"


def reassemble(manifest, available, out_path):
    """Rebuild a split upload. available: {sha256: path} of every uploaded file. Parts are matched by CONTENT; each
    part and the whole are verified; anything short of an exact rebuild is reported and nothing is produced."""
    parts = manifest.get("parts") if isinstance(manifest, dict) else None
    shaped = (isinstance(parts, list) and parts and all(isinstance(p, dict) and isinstance(p.get("file"), str)
                                                         and isinstance(p.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", p["sha256"])
                                                         for p in parts)
              and isinstance(manifest.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", manifest["sha256"]))
    res = {"name": manifest.get("name") if isinstance(manifest, dict) else None,
           "expected": manifest.get("sha256") if isinstance(manifest, dict) else None,
           "parts": len(parts) if isinstance(parts, list) else 0}
    if not isinstance(manifest, dict) or manifest.get("format") != PARTS_FORMAT or not shaped:
        return dict(res, state="MANIFEST_INVALID")                                                # hardening H9
    missing = [p["file"] for p in manifest["parts"] if p.get("sha256") not in available]
    if missing:
        return dict(res, state="PARTS_INCOMPLETE", missing=missing)
    h = hashlib.sha256()
    with open(out_path, "wb") as out:
        for p in manifest["parts"]:
            ph = hashlib.sha256()
            with open(available[p["sha256"]], "rb") as src:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    ph.update(chunk)
                    h.update(chunk)
                    out.write(chunk)
            if ph.hexdigest() != p["sha256"]:
                os.remove(out_path)
                return dict(res, state="PART_MISMATCH", part=p["file"])
    if h.hexdigest() != manifest["sha256"]:
        os.remove(out_path)
        return dict(res, state="WHOLE_MISMATCH", got=h.hexdigest())
    return dict(res, state="REASSEMBLED", path=out_path, partShas=[p["sha256"] for p in manifest["parts"]])
