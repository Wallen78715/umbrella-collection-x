"""REPRODUCE A SOVEREIGN SYSTEM'S OWN GATE FROM ITS BUNDLE ONLY.

Clone -> detach at the pinned ref -> confirm commit AND tree -> run the system's own command under a SourceGuard.
Green requires the completion markers ('Ran N>0 tests' and a final 'OK'); exit status 0 alone is not a result.
"""
import os
import re
import shutil
import subprocess
import tempfile
import time

from .intake import resolve_ref, git
from .child_env import child_env
from .child_run import run_limited
from .lock import SourceGuard, SourceMoved

RAN = re.compile(r"^Ran (\d+) tests? in ([0-9.]+)s", re.M)
OK = re.compile(r"^OK( \(.*\))?\s*$", re.M)


def parse_unittest(output):
    ran = RAN.findall(output)
    return {"ran": int(ran[-1][0]) if ran else 0, "ok": bool(OK.search(output)),
            "failed": bool(re.search(r"^FAILED \(", output, re.M))}


def parse_json_verdict(output, ok_verdict):
    """A gate that prints its own verdict as a JSON line (Lion Beat: {"verdict", "tests_pass", "tests_fail", ...})."""
    import json as _json
    lines = output.splitlines()
    # a gate may print its verdict pretty-printed over several lines (Lion Land): try each '{' ... '}' block, last first
    for i in reversed([k for k, ln in enumerate(lines) if ln.strip() == "{"]):
        for j in range(i + 1, len(lines)):
            if lines[j].strip() == "}":
                try:
                    d = _json.loads("\n".join(lines[i:j + 1]))
                except ValueError:
                    break
                if isinstance(d, dict) and "verdict" in d:
                    output = _json.dumps(d)                       # re-enter the one-line path below
                break
        else:
            continue
        if output.startswith("{"):
            break
    for line in reversed(output.splitlines()):
        line = line.strip()
        if line.startswith("{") and '"verdict"' in line:
            try:
                d = _json.loads(line)
            except ValueError:
                continue
            ran = int(d.get("tests_pass") or 0) + int(d.get("tests_fail") or 0)
            detail = {k: d[k] for k in ("failed", "census", "coverage", "mayBeCalledFull", "unit", "runs", "recoveryVerify",
                                         "byteIdentityEveryRun", "carrier", "statement") if k in d}
            return {"ran": ran, "ok": d.get("verdict") == ok_verdict and not d.get("tests_fail"),
                    "failed": bool(d.get("tests_fail")), "verdict": d.get("verdict"), "batteries": d.get("batteries"),
                    "gateDetail": detail}                     # the gate's own account of WHY, kept with the evidence
    return {"ran": 0, "ok": False, "failed": False, "verdict": None}


def parse_gate_summary(output, green_line):
    """A gate that prints 'GATE GREEN|RED ...' then one PASS/FAIL line per battery and PROBLEM lines (Hollywood Zero).
    Green only when the verdict line is the gate's own green line, no battery FAILed and no PROBLEM was printed."""
    lines = [ln.strip() for ln in output.splitlines()]
    verdict = next((ln.split()[1] for ln in lines if ln.startswith("GATE ") and len(ln.split()) > 1), None)
    passed = sum(1 for ln in lines if ln.startswith("PASS "))
    failed = sum(1 for ln in lines if ln.startswith("FAIL "))
    problems = [ln[8:].strip() for ln in lines if ln.startswith("PROBLEM")]
    ok = any(ln.startswith(green_line) for ln in lines) and failed == 0 and not problems and passed > 0
    return {"ran": passed + failed, "ok": ok, "failed": bool(failed or problems), "verdict": verdict, "unit": "batteries",
            "gateDetail": {"failed": [ln.split()[1] for ln in lines if ln.startswith("FAIL ") and len(ln.split()) > 1],
                           "problems": problems[:10]}}


def parse_text_marker(output, marker):
    """A verifier that prints one success line (HealthKidz: 'RECOVERY VERIFY OK ...'). The unit is verifier runs."""
    ok = any(ln.startswith(marker) for ln in output.splitlines())
    return {"ran": 1 if ok else 0, "ok": ok, "failed": not ok, "verdict": marker if ok else None, "unit": "verifier runs",
            "lastLines": [ln[:200] for ln in output.strip().splitlines()[-4:]]}


def reproduce(bundle, ref, expect_commit, expect_tree, command, workdir, timeout=3600, may_write=(), parser=None,
              extra_env=None):
    """parser: None (unittest summary) or ("json-verdict", "<the gate's own success verdict>")."""
    rec = {"ref": ref, "command": command, "result": "NOT_RUN", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if may_write:
        rec["declaredWrites"] = list(may_write)
    root = tempfile.mkdtemp(prefix="repro-", dir=workdir)
    try:
        git("clone", "-q", bundle, root)
        git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", resolve_ref(root, ref), cwd=root)
        commit, tree = git("rev-parse", "HEAD", cwd=root), git("rev-parse", "HEAD^{tree}", cwd=root)
        rec.update(commit=commit, tree=tree)
        if (commit, tree) != (expect_commit, expect_tree):
            rec["result"] = "REFUSED_IDENTITY_MISMATCH"
            return rec
        started = time.time()
        try:
            with SourceGuard(root, may_write=may_write) as g:
                # bytecode caches are not source; keep them out rather than loosen the guard
                env = child_env(os.path.join(workdir, "home-" + os.path.basename(root)), extra_env)   # H15
                os.makedirs(env["HOME"], exist_ok=True)
                p = run_limited(command, root, env, timeout, shell=True)                        # bounded (H18)
            rec["sourceUnchanged"] = True
        except SourceMoved as e:
            rec.update(result="VOID_SOURCE_MOVED", detail=str(e)[:400])
            return rec
        except subprocess.TimeoutExpired:
            rec["result"] = "TIMEOUT"
            return rec
        out = p.stdout + "\n" + p.stderr
        parsed = (parse_json_verdict(out, parser[1]) if parser and parser[0] == "json-verdict" else
                  parse_text_marker(out, parser[1]) if parser and parser[0] == "text-marker" else
                  parse_gate_summary(out, parser[1]) if parser and parser[0] == "gate-summary" else parse_unittest(out))
        rec.update(exitStatus=p.returncode, seconds=round(time.time() - started, 1), **parsed)
        rec["tail"] = [ln for ln in out.strip().splitlines() if ln.startswith(("Ran ", "OK", "FAILED"))][-3:]
        rec["result"] = "GREEN" if (p.returncode == 0 and parsed["ran"] > 0 and parsed["ok"]) else "NOT_GREEN"
        return rec
    finally:
        shutil.rmtree(root, ignore_errors=True)
