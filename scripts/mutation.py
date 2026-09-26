#!/usr/bin/env python3
"""MUTATION PROGRAMME (§085). Each mutant breaks exactly one guard; its OWNING test module must fail.

A mutant whose anchor text is not found exactly once is NOT_APPLIED and fails the run (a harness that silently skips
is worse than none). The unmutated copy must be green first, or nothing is counted.

    python3 scripts/mutation.py      # prints one line per mutant and a summary; exit 0 only if every mutant is KILLED
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# (id, file, exact anchor, replacement, owning test module, what it breaks)
MUTANTS = [
    ("M01", "empire/truth.py", "if rank(presented_state) > rank(source_state):", "if False:",
     "tests.test_journeys", "relays may strengthen claims"),
    ("M02", "empire/truth.py", '"MIND": "MODEL_OUTPUT",', '"MIND": "FOUNDER_DECISION",',
     "tests.test_journeys", "MIND may originate decisions"),
    ("M03", "empire/intake.py", 'problems.append("CHECKSUM MISMATCH: %s (claimed %s)"', 'pass  # ("CHECKSUM MISMATCH: %s (claimed %s)"',
     "tests.test_intake", "sidecar mismatch ignored"),
    ("M04", "empire/intake.py", '        blockers.append("no independent checksum anchor")', "        pass",
     "tests.test_intake", "unanchored artifacts become eligible"),
    ("M05", "empire/intake.py", 'return name.startswith("/") or', 'return False and name.startswith("/") or',
     "tests.test_intake", "path traversal accepted"),
    ("M06", "empire/intake.py", "    return original_sha256 in inner", "    return True",
     "tests.test_intake", "duplicate claims believed without hash"),
    ("M07", "empire/intake.py", 'if classification.get("class") == "TRACK2_REFERENCE":', 'if False:',
     "tests.test_intake", "Track-2 material onboarded as a product"),
    ("M08", "empire/edgegate.py", 'reasons.append("CANDIDATE_NOT_ADMITTED" if key in cands else "SPOOFED_IDENTITY")', "pass",
     "tests.test_gates", "spoofed or stale identity accepted"),
    ("M09", "empire/edgegate.py", "and request.get(\"capability\") in d.get(\"capabilities\", [])):", "):",
     "tests.test_gates", "a decision for one capability authorises another"),
    ("M10", "empire/edgegate.py", "int(a.group(2)) <= int(b.group(2))", "True",
     "tests.test_gates", "newer-minor callers accepted"),
    ("M11", "empire/edgegate.py", 'reasons.append("ABOVE_TRUTH_CEILING")', "pass",
     "tests.test_gates", "MIND can be asked for evidence"),
    ("M12", "empire/edgegate.py", "or not (known and known.get(\"childFacing\")) or not grant", "or not grant",
     "tests.test_gates", "child data to non-child-facing systems"),
    ("M13", "empire/edgegate.py", 'reasons.append("NOT_AN_EMPIRE_PARTICIPANT")', "pass",
     "tests.test_gates", "Track-2 line acts inside the Empire"),
    ("M14", "empire/edgegate.py", 'and gate["connectionState"] == "CONNECTED"}', "}",
     "tests.test_gates", "contract acceptance reported as delivery"),
    ("M15", "empire/census.py", 'readiness["TECHNOLOGY"] = "BUILDER_TESTED"', 'readiness["TECHNOLOGY"] = "READY"',
     "tests.test_census", "passing tests become launch readiness"),
    ("M16", "empire/census.py", '"NOT_IMPLEMENTED", evidence=["passport identity.brain', '"IMPLEMENTED", evidence=["passport identity.brain',
     "tests.test_census", "MIND claimed as a general reasoner"),
    ("M17", "empire/census.py", 'identityState="CONFIRMED" if confirmed else ("CONFIRMED_BY_PIN" if by_pin else "OBSERVED")',
     'identityState="CONFIRMED"', "tests.test_census", "observed identity promoted to confirmed"),
    ("M18", "empire/synthesis.py", 'if cap is None or cap["state"] != "IMPLEMENTED":', "if False:",
     "tests.test_journeys", "brief fakes MIND synthesis"),
    ("M19", "empire/journeys.py", '        except Exception as e:     # isolation', '        except ZeroDivisionError as e:     # isolation',
     "tests.test_journeys", "one broken record breaks the whole brief"),
    ("M20", "empire/journeys.py", '    if not result.get("provenance"):', "    if False:",
     "tests.test_journeys", "Captain relays without provenance"),
    ("M21", "empire/universe.py", 'if not hmac.compare_digest(_mac(key, body), str(claim.get("mac", ""))):', "if False:",
     "tests.test_universe", "forged progression claims accepted"),
    ("M22", "empire/universe.py", 'if (claim["issuer"], claim["nonce"]) in self.seen:', "if False:",
     "tests.test_universe", "replayed claims accepted"),
    ("M23", "empire/universe.py", "        if extra:\n", "        if False:\n",
     "tests.test_universe", "raw progress data crosses products"),
    ("M24", "empire/universe.py", 'if any(m in name for m in CAPTAIN_MARKS) or appearance.get("isCaptain"):', "if False:",
     "tests.test_universe", "counterfeit Captain as My Lion"),
    ('M25', 'empire/lock.py', '        if self._filtered(self.after) != self._filtered(self.before):', '        if False:',
     'tests.test_lock', 'evidence credited against moving source [anchor retargeted 2026-09-26: stale since before candidate-19]'),
    ("M26", "empire/lock.py", "            return False            # an unreadable lock", "            return True            # an unreadable lock",
     "tests.test_lock", "corrupt locks broken as stale"),
    ("M27", "empire/reproduce.py", 'p.returncode == 0 and parsed["ran"] > 0 and parsed["ok"]', 'p.returncode == 0',
     "tests.test_lock", "exit status 0 counted as green"),
    ("M28", "empire/fabric.py", '            if c["hashAnchor"] == "CHECKSUM_PENDING_VERIFICATION":', "            if False:",
     "tests.test_census", "unanchored artifacts raise no incident"),
    ("M29", "empire/guards.py", "    if not asserted or not asserted <= covered:", "    if not asserted:",
     "tests.test_query", "WHITEBOXX evidence widened beyond its scope"),
    ("M30", "empire/guards.py", '    if sysrec is None or not sysrec.get("candidates"):', "    if sysrec is None:",
     "tests.test_query", "evidence accepted from a system with no artifact"),
    ("M31", "empire/guards.py", '    if r.get("status") != "CURRENT":', "    if False:",
     "tests.test_query", "superseded ruling revived"),
    ('M32', 'empire/guards.py', '            if ((v in ("READY", "INDEPENDENTLY_REVIEWED") and not s.get("admitted")) or', '            if ((False) or',
     'tests.test_query', 'missing asset shown ready [anchor retargeted 2026-09-26: stale since before candidate-19]'),
    ("M33", "empire/mind_live.py", '"factDemandRefused": V(vq(bad_fact)) is False,', '"factDemandRefused": True,',
     "tests.test_mind_live", "a MIND that accepts FACT demands is verified"),
    ("M34", "empire/probe_common.py", "    if broken:\n", "    if False:\n",
     "tests.test_mind_live", "broken self-laws still VERIFIED"),
    ("M35", "empire/probe_common.py", '        if got != {"commit": pin["commit"], "tree": pin["tree"]}:', "        if False:",
     "tests.test_mind_live", "probe runs an unpinned MIND"),
    ("M36", "empire/mind_live.py", "    if not compatible(EMPIRE_API, out[\"api\"]):", "    if False:",
     "tests.test_mind_live", "incompatible MIND API verified"),
    ("M37", "empire/query.py", "    sim = copy.deepcopy(state)\n    sim[\"systems\"][system][\"candidates\"] = []",
     "    sim = state\n    sim[\"systems\"][system][\"candidates\"] = []", "tests.test_query", "what-if mutates the twin"),
    ("M38", "empire/census.py", '        if any((c.get("lastProbe") or {}).get("state") == "VERIFIED" for c in s["candidates"]):',
     "        if True:", "tests.test_census", "federation readiness without a verified probe"),
    ("M39", "empire/census.py", '    def rd(*p):\n        with open(os.path.join(base, *p), encoding="utf-8") as f:\n            return json.load(f)',
     '    def rd(*p):\n        return json.load(open(os.path.join(base, *p), encoding="utf-8"))', "tests.test_state",
     "state derivation leaks file handles (FAIL-003)"),
    ("M40", "empire/captain_live.py", '"bodyNotConnected": out["layers"].get("CAPTAIN_BODY") == "NOT CONNECTED",',
     '"bodyNotConnected": True,', "tests.test_captain_live", "Captain may fabricate body sensing"),
    ("M41", "empire/captain_live.py", '"deterministicBrainOnly": bool(out["brain"]) and all("deterministic" in str(v) for v in out["brain"].values()),',
     '"deterministicBrainOnly": True,', "tests.test_captain_live", "hidden model brain passes"),
    ("M42", "empire/edgegate.py", '                and c.get("surface", True) and passport_ok}', "                and passport_ok}",
     "tests.test_captain_live", "Captain internals exported through its gate"),
    ("M43", "empire/edgegate.py", '    passport_ok = bool(cur) and (cur.get("lastProbe") or {}).get("state") == "VERIFIED"',
     "    passport_ok = bool(cur)", "tests.test_gates", "trust without a passport probe (FR-T1-017)"),
    ("M44", "empire/fabric.py", "        if i[\"key\"] in answered:", "        if False:",
     "tests.test_journeys", "answered questions keep nagging the Founder"),
    ("M45", "empire/journeys.py", '            "relayedBy": RELAY_HARNESS, "isCaptain": False}', "            }",
     "tests.test_journeys", "harness relay passed off as Captain (FR-T1-015)"),
    ("M46", "empire/synthesis.py", '            v.append("UNCITED: %s cites no source (manufactured evidence)" % tag)', "            pass",
     "tests.test_synthesis", "uncited synthesis accepted (manufactured evidence)"),
    ("M47", "empire/synthesis.py", "        if missing:\n", "        if False:\n",
     "tests.test_synthesis", "citations to sources never supplied accepted"),
    ("M48", "empire/synthesis.py", "and st.get(\"state\") not in UNRESOLVED:", "and False:",
     "tests.test_synthesis", "conflict resolved as fact"),
    ("M49", "empire/synthesis.py", "            if sid in src and echoed != src[sid][\"text\"]:", "            if False:",
     "tests.test_synthesis", "source truth silently altered"),
    ("M50", "empire/synthesis.py", '    if response.get("label") != "ADVISORY":', "    if False:",
     "tests.test_synthesis", "synthesis not labelled advisory"),
    ("M51", "empire/synthesis.py", '            if rank(st.get("state")) > rank(CEILING):', "            if False:",
     "tests.test_synthesis", "synthesis claims evidence strength"),
    ('M52', 'empire/census.py', '    return (c["hashAnchor"] in ANCHORED and c["reproduced"] in BATTERY_ACCEPTED', '    return (True and c["reproduced"] in BATTERY_ACCEPTED',
     'tests.test_gates', 'checksum-pending candidate admitted (FR-T1-014) [anchor retargeted 2026-09-26: stale since before candidate-19]'),
    ("M53", "empire/edgegate.py", "        elif known.get(\"admitted\") is None:\n            reasons.append(\"REQUESTER_NOT_ADMITTED\")\n",
     "", "tests.test_gates", "unadmitted system acts in the Empire"),
    ("M54", "empire/intake.py", "if hits and len(top) == len(hits) and len({e[\"sha256\"] for e in hits}) == 1:",
     "if hits:", "tests.test_intake", "an estate that CONTAINS a package collapsed as its duplicate"),
    ("M55", "empire/intake.py", 'or anchors.get(node.get("sha256")) == node.get("sha256")', "or bool(anchors)",
     "tests.test_intake", "a checksum keyed by NAME anchors bytes (FR-T1-020)"),
    ("M56", "empire/census.py", '    depth = {c["commit"]: sum(1 for o in cands if (o["commit"], c["commit"]) in anc) for c in cands}',
     '    depth = {c["commit"]: 0 for c in cands}', "tests.test_census", "labels, not lineage, decide which candidate is newest"),
    ("M57", "empire/fabric.py", '            status, detail = "REGISTERED_FROM_CHAT", ', '            status, detail = "PRESENT", ',
     "tests.test_state", "prose-only governance counted as a present file"),
    ("M58", "empire/intake.py", "        if len(infos) > MAX_MEMBERS:", "        if False:",
     "tests.test_intake", "archive-bomb member limit ignored"),
    ("M59", "empire/track2.py", '    return "UNATTRIBUTED"', '    return "WHITEBOXX_ABSENT_DIRECT"',
     "tests.test_track2", "a real Track-2 failure excused as a missing dependency"),
    ("M60", "empire/track2.py", '    bad_tests = {r["id"] for r in o["records"] if r["level"] in ("TEST", "SUBTEST")}',
     '    bad_tests = {r["id"] for r in o["records"]}', "tests.test_track2", "setup-level records counted as tests (FR-T1-023)"),
    ("M61", "scripts/build_state.py", '        lock = hold_writer(ROOT, "build_state")', '        lock = type("L", (), {"release": lambda self: None})()',
     "tests.test_lock", "state written without holding the writer lock (FAIL-006)"),
    ("M62", "scripts/battery.py", "    if held:\n", "    if False:\n", "tests.test_lock", "battery credits evidence under a foreign writer lock"),
    ("M63", "empire/cost.py", '            out[sid] = _row(dict(unknown), ["no cost evidence in any supplied artifact"])',
     '            out[sid] = _row({d: "NONE_OBSERVED" for d in DIMENSIONS}, ["no cost evidence in any supplied artifact"])',
     "tests.test_cost", "no evidence reported as no cost (§078)"),
    ("M64", "empire/fabric.py", "        if r.get(\"at\"):                                   # undated evidence", "        if True:  # undated evidence",
     "tests.test_state", "undated evidence given a date on the timeline (§067)"),
    ("M65", "empire/harness.py", "    return sorted(set(requested) - set(known))", "    return []",
     "tests.test_harness", "a mutation run naming unknown mutants reports success"),
    ("M66", "empire/assets.py", '    a = approvals.get(entry.get("sha256")) if isinstance(entry.get("sha256"), str) else None',
     '    a = {"class": "CANONICAL", "decisionId": "D-ART-1", "source": "name"} if "CANON" in str(entry.get("name", "")) else None',
     "tests.test_assets", "a file name makes an asset canon (§073)"),
    ("M67", "empire/assets.py", '    return bool(r) and r.get("status") == "CURRENT"', '    return True',
     "tests.test_assets", "an invented or superseded decision approves an asset (§073/§074)"),
    ("M68", "empire/assets.py", '    if record.get("createdBy") in ("AI", "MIND", "CAPTAIN_MIND", "UMBRELLA"):', "    if False:",
     "tests.test_assets", "a machine creates a right (§075)"),
    ("M69", "empire/assets.py", "            if n not in dst and not (form and form.lower() in dst):", "            if False:",
     "tests.test_assets", "translation alters a canon name (§076)"),
    ("M71", "empire/resume.py", '            return a == b or subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=wd).returncode == 0',
     "            return True", "tests.test_resume", "diverged Track-1 bundles resumed as if linear (fork missed)"),
    ("M72", "empire/resume.py", '    return {"class": "TRACK1_SELF", "why": "carries Track-1 candidate tags %s" % sorted(tags)[-3:]}',
     "    return None", "tests.test_resume", "Track 1's own bundle left unclassified at intake"),
    ("M73", "empire/intake.py", '    if h.hexdigest() != manifest["sha256"]:', "    if False:",
     "tests.test_upload_kit", "a rebuilt upload accepted without matching its whole checksum"),
    ("M74", "empire/intake.py", '            if ph.hexdigest() != p["sha256"]:', "            if False:",
     "tests.test_upload_kit", "a part that is not what the manifest says is accepted"),
    ("M75", "scripts/intake_uploads.py", "        if not kids:\n            return", "        if True:\n            return",
     "tests.test_intake_script", "an estate archive is never opened; its packages are never taken in (R2)"),
    ("M76", "scripts/intake_uploads.py", "            if msha in side_ok:\n                anchors[msha] = msha",
     "            if False:\n                anchors[msha] = msha", "tests.test_intake_script",
     "a member named in the estate's checksum list is not credited with its own hash (FR-T1-038)"),
    ("M77", "empire/intake.py", '            elif not own:\n                container_only.append(node["sha256"][:16])',
     "            elif not own:\n                pass", "tests.test_intake",
     "a container's checksum authenticates the bundles inside it (FR-T1-038 violated)"),
    ("M78", "scripts/intake_uploads.py", '                rec["inspection"]["_path"] = path       # a BARE bundle', '                pass  # a BARE bundle',
     "tests.test_intake_script", "a bare bundle upload crashes intake (R1)"),
    ("M79", "scripts/intake_uploads.py", '    return "%s-%s.json" % (flat, hashlib.sha256(name.encode()).hexdigest()[:8]) if flat != name else name + ".json"',
     '    return name + ".json"', "tests.test_intake_script", "member evidence written into subfolders the census never reads (R3)"),
    ("M80", "empire/intake.py", '            ps = re.match(r"^SHA256\\s+([0-9A-Fa-f]{64})(\\s|$)", line)', "            ps = None",
     "tests.test_intake", "a PowerShell checksum file is silently ignored"),
    ("M81", "empire/intake.py", '    text = (raw.decode("utf-16", errors="replace") if raw[:2] in (b"\\xff\\xfe", b"\\xfe\\xff")     # hardening H6',
     '    text = (raw.decode("utf-8-sig", errors="replace") if False     # hardening H6',
     "tests.test_intake", "a UTF-16 (PowerShell 5) checksum file is silently ignored"),
    ("M82", "empire/package_spec.py", "    if not isinstance(m[\"limitations\"], list) or not m[\"limitations\"]:", "    if False:",
     "tests.test_package", "a package claiming no limitations is admitted"),
    ("M83", "empire/package_spec.py", '    elif m["reviewState"] == "INDEPENDENTLY_REVIEWED" and (not m.get("reviewer") or m.get("reviewer") == m.get("builder")):',
     "    elif False:", "tests.test_package", "a builder certifies its own independent review (§106)"),
    ("M84", "empire/package_spec.py", '    elif int(km.group(1)) < int(km.group(2)) and not mu.get("survivors"):', "    elif False:",
     "tests.test_package", "mutation survivors hidden in a package"),
    ("M85", "empire/candidate.py", "        ok = os.path.exists(os.path.join(ROOT, evidence)) and os.path.exists(os.path.join(ROOT, test))",
     "        ok = True", "tests.test_package", "an endgame item claimed without its evidence (§100)"),
    ("M86", "empire/intake.py", "        if dups:\n", "        if False:\n", "tests.test_fuzz",
     "duplicate member names let one member hide another (H3)"),
    ("M87", "empire/intake.py", '    if not has_bundle and anchors.get(rec.get("sha256")) != rec.get("sha256") and rec.get("sha256") not in good_claims:',
     "    if False:", "tests.test_fuzz", "an archive with no bundle and no checksum passes as verified (H4)"),
    ("M89", "empire/universe.py", '            raise ContractRefused("MALFORMED_CLAIM", "a claim is an object of text/number fields")',
     "            pass", "tests.test_fuzz", "a malformed progression claim crashes the verifier (H8)"),
    ("M90", "empire/capability_probe.py", "    if not refused:\n", "    if False:\n",
     "tests.test_capability_probe", "a MIND that accepts unknown formats passes the capability probe"),
    ("M91", "empire/capability_probe.py", '    failed = sorted(k for k, v in ops.items() if not v.get("ok") or not v.get("truth"))',
     '    failed = sorted(k for k, v in ops.items() if not v.get("ok"))', "tests.test_capability_probe",
     "an operation that answers without a truth label counts as exercised"),
    ("M92", "empire/census.py", '    ok = [p for p in inp.get("capabilityProbes", []) if p.get("system") == system and p.get("state") == "EXERCISED"]',
     '    ok = [p for p in inp.get("capabilityProbes", []) if p.get("system") == system]', "tests.test_capability_probe",
     "a failed capability probe still adds 'exercised' evidence"),
    ("M93", "empire/capability_probe.py",
     '    failed = sorted(k for k, v in ops.items() if not v.get("ok")) + sorted("%s (%s)" % (k, raised[k]) for k, v in refusals.items() if not v)',
     '    failed = sorted(k for k, v in ops.items() if not v.get("ok"))', "tests.test_capability_probe",
     "Captain passes although a refusal (tamper, fact, promotion) did not hold"),
    ("M94", "empire/capability_probe.py", "    refusals = {k: v == EXPECTED_REFUSALS.get(k) for k, v in raised.items()}",
     "    refusals = {k: bool(v) for k, v in raised.items()}", "tests.test_capability_probe",
     "an unrelated crash counts as Captain refusing"),
    ("M95", "empire/capability_probe.py", '    refused = out["refusesUnknownFormat"] == EXPECTED_REFUSALS["unknownFormat"]',
     '    refused = bool(out["refusesUnknownFormat"])', "tests.test_capability_probe", "an unrelated crash counts as MIND refusing a format"),
    ("M96", "empire/probe_common.py", '        env = child_env(os.path.join(wd, "home"))            # product code never sees',
     '        env = dict(os.environ, HOME=os.path.join(wd, "home"))            # product code never sees',
     "tests.test_child_env", "probe children inherit the builder's environment (H15)"),
    ('M97', 'empire/reproduce.py', '                env = child_env(os.path.join(workdir, "home-" + os.path.basename(root)), extra_env)   # H15', '                env = dict(os.environ)   # H15',
     'tests.test_child_env', "reproduced batteries inherit the builder's environment (H15) [anchor retargeted 2026-09-26: stale since before candidate-19]"),
    ("M98", "empire/track2.py", '        env = child_env(os.path.join(wd, "home"))            # Track-2 code never sees',
     '        env = dict(os.environ, HOME=os.path.join(wd, "home"))            # Track-2 code never sees',
     "tests.test_child_env", "Track-2 code inherits the builder's environment (H15)"),
    ("M99", "empire/atomic.py", "            os.remove(tmp)\n", "            pass\n", "tests.test_atomic",
     "a failed write leaves a temporary file behind (H16)"),
    ("M100", "empire/census.py", '        if n.endswith(".json"):                            # a stray temporary file is never read as a fact (H16)',
     "        if True:", "tests.test_atomic", "a stray temporary file is read as a fact (H16)"),
    ("M101", "empire/child_run.py", "    f.seek(max(0, size - keep))", "    f.seek(0)", "tests.test_child_run",
     "a product's whole output is read back into the builder (H18)"),
    ("M102", "empire/child_run.py", '    return apply if resource is not None else None       # the resource module exists only on POSIX systems',
     "    return None", "tests.test_child_run", "product code runs without memory or file-size limits (H18)"),
    ("M103", "empire/child_run.py", "            _kill_group(proc)                     # leftovers of a normal exit die too",
     "            pass", "tests.test_child_run", "processes a product started outlive a normal run (H19)"),
    ("M104", "empire/child_run.py", "            _kill_group(proc)\n            proc.wait()\n            raise",
     "            proc.wait()\n            raise", "tests.test_child_run", "a timed-out product keeps running until it finishes (H19)"),
    ("M105", "empire/census.py", '"CONTAINER_ANCHORED" if ext else   # FR-T1-038: not admissible',
     '"EXTERNAL_VERIFIED" if ext else   # FR-T1-038: not admissible', "tests.test_census_units",
     "a container-only external checksum makes a bundle admissible (FR-T1-038 violated)"),
    ("M106", "empire/guards.py", '    if not sysrec.get("admitted"):', "    if False:", "tests.test_query",
     "a registered but unadmitted system originates evidence (H20: passport before trust)"),
    ("M107", "empire/guards.py", 'if ((v in ("READY", "INDEPENDENTLY_REVIEWED") and not s.get("admitted")) or',
     'if ((v in ("READY", "INDEPENDENTLY_REVIEWED") and not s["candidates"]) or', "tests.test_query",
     "a registered but unadmitted system can be presented READY (H21)"),
    ("M108", "empire/customs.py", '        if c["hashAnchor"] not in ANCHORED:',
     '        if c["hashAnchor"] not in ("SIDECAR_VERIFIED", "SIDECAR_AND_EXTERNAL_VERIFIED", "EXTERNAL_VERIFIED"):',
     "tests.test_customs", "customs keeps its own out-of-date list of anchor states"),
    ("M109", "empire/lock.py", "if not self._declared(ln[3:].strip())]", "if self._declared(ln[3:].strip())]",
     "tests.test_declared_writes", "declaring one writable file lets every OTHER write through"),
    ("M110", "empire/reproduce.py", '"ok": d.get("verdict") == ok_verdict and not d.get("tests_fail"),',
     '"ok": d.get("verdict") == ok_verdict,', "tests.test_declared_writes", "a gate with failing tests counts as green"),
    ("M111", "empire/lionbeat_live.py", '"statesInVocabulary": bool(states) and all(v in states for v in caps.values()),',
     '"statesInVocabulary": True,', "tests.test_lionbeat_live", "Lion Beat's undeclared capability states pass unnoticed"),
    ("M112", "empire/lionbeat_live.py", '"sensingBlocked": bool(api.get("blocked")) and all(s == "BLOCKED" for _, s in api["blocked"]),',
     '"sensingBlocked": True,', "tests.test_lionbeat_live", "a children's game with its camera or biometrics enabled passes"),
    ("M113", "empire/lionland_live.py", '"bridgesNotFaked": bool(bridges) and all(v == "BLOCKED_EXTERNAL" for v in bridges.values()),',
     '"bridgesNotFaked": True,', "tests.test_lionland_live", "a world claiming live bridges to other Lion products passes"),
    ("M114", "empire/lionland_live.py", '"secretsNeverRevealed": all(set(s) <= {"name", "present"} for s in secrets),',
     '"secretsNeverRevealed": True,', "tests.test_lionland_live", "diagnostics revealing a secret's value pass"),
    ("M115", "empire/census.py", '    if (repro.get("commit"), repro.get("tree")) != (commit, tree):', "    if False:",
     "tests.test_census_units", "a reproduction at another commit is credited to the candidate (H23)"),
    ("M116", "empire/census.py", '            and bool(c.get("canonicalProductManifest")) and c.get("byteIdentity") is True and c.get("sourceStability") is True',
     '            and bool(c.get("canonicalProductManifest")) and c.get("sourceStability") is True', "tests.test_census_units",
     "a verification carrier counts without proving the product bytes identical (FR-T1-039)"),
    ("M117", "empire/drivers/healthkidz_master.py", '    identity_ok = all(r["byteIdentityBefore"] and r["byteIdentityAfter"] and r["carrierStable"] for r in runs)',
     '    identity_ok = all(r["byteIdentityBefore"] for r in runs)', "tests.test_healthkidz_driver",
     "a product substituted during a run, or a moved carrier, goes unnoticed (FR-T1-039)"),
    ("M118", "empire/healthkidz_live.py", '"neverActsOutward": bool(entries) and not any(v.get(f) is True for v in entries.values() for f in OUTWARD),',
     '"neverActsOutward": bool(entries),', "tests.test_healthkidz_live", "a children's product claiming it can notify, report or block passes"),
    ("M119", "empire/healthkidz_live.py", '"authenticationFirst": bool(o.get("anon")) and all(c in (401, 403) for c in o["anon"].values()) and o.get("forged") == 401,',
     '"authenticationFirst": bool(o.get("anon")),', "tests.test_healthkidz_live", "registries answering without a session, or to a forged token, pass"),
    ("M120", "empire/reproduce.py", '"checkout", "-q", "--detach", resolve_ref(root, ref), cwd=root)',
     '"checkout", "-q", "--detach", ref, cwd=root)', "tests.test_declared_writes",
     "a branch-named candidate cannot be reproduced from a fresh clone (the Hollywood Zero failure)"),
    ("M121", "empire/hollywoodzero_live.py", '"neverWritesTheUniverse": s("universe_write") == "IMPOSSIBLE" and s("publishing_gateway") == "NOT CONNECTED",',
     '"neverWritesTheUniverse": s("publishing_gateway") == "NOT CONNECTED",', "tests.test_hollywoodzero_live",
     "a studio that can write the Universe passes"),
    ("M122", "empire/hollywoodzero_live.py", '"isolatedFromTheUniverse": (iso.get("verdict") == "ISOLATED" and iso.get("universe_modules_loaded") == []',
     '"isolatedFromTheUniverse": (iso.get("universe_modules_loaded") == []', "tests.test_hollywoodzero_live",
     "a studio whose own isolation self-test fails passes"),
    ("M123", "empire/rawgit.py", '    return bool(root) and bool(rel) and ".." not in rel.split("/") and bool(ALLOWED.match(rel))',
     '    return bool(root) and bool(rel)', "tests.test_rawgit",
     "an archive's .git config and hooks are taken into the reconstruction (hostile input)"),
    ("M124", "empire/rawgit.py", '        if fsck.returncode != 0:\n            return None, facts',
     '        if False:\n            return None, facts', "tests.test_rawgit", "a corrupt carried repository is trusted without fsck"),
    ("M125", "empire/census.py", '                return {"artifact": name, "anchor": "CARRIER_HASH_VERIFIED" if carrier_own else "CONTAINER_ANCHORED",',
     '                return {"artifact": name, "anchor": "SIDECAR_VERIFIED" if carrier_own else "CONTAINER_ANCHORED",',
     "tests.test_rawgit", "a repository rebuilt from raw files is anchored as if it had its own hash (FR-T1-038)"),
    ("M70", "empire/cockpit.py", '    for kind, v in sorted((state.get("assets") or {}).get("captain", {}).items()):',
     "    for kind, v in []:", "tests.test_state", "search box suggests a term the index cannot find (§066)"),
    ("T01", "empire/transport.py", '    if verdict["verdict"] != "ACCEPT_BY_CONTRACT":', "    if False:",
     "tests.test_transport", "a request the Edge Gate refused is routed anyway"),
    ("T02", "empire/transport.py", '    if not verdict["deliverable"]:', "    if False:",
     "tests.test_transport", "a contract-only acceptance reported as a delivery"),
    ("T03", "empire/transport.py", '"capability": cap, "purpose": PURPOSE})', '"capability": cap, "purpose": "ANY"})',
     "tests.test_transport", "kernel grants diverge from the gates (gate and kernel answer the same question differently)"),
    ("C01", "empire/census.py", 'and ident.get("commit") == adm["commit"] and ident.get("tree") == adm["tree"])', ')',
     "tests.test_connections", "a connection proven at another identity counts as connected"),
    ("C02", "empire/census.py", 'rec.get("gateVerdict") == "ACCEPT_BY_CONTRACT" and rec.get("kernelState") == "RESULT"',
     'rec.get("gateVerdict") == "ACCEPT_BY_CONTRACT"', "tests.test_connections", "a connection that was never answered counts as connected"),
    ("C03", "empire/census.py", '            s["externalBlockers"].append("CONNECTION_EVIDENCE_REJECTED', '            pass  # ("CONNECTION_EVIDENCE_REJECTED',
     "tests.test_connections", "rejected connection evidence dropped silently"),
    ("S01", "empire/slots.py", "FK.load(os.path.join(root, ev[\"path\"]), mode=\"production\")", "FK.load(os.path.join(root, ev[\"path\"]), mode=\"integration\")",
     "tests.test_slots", "a development key fills the production Founder-key slot"),
    ("S02", "empire/slots.py", "                  and not any(b in str(r[\"reviewer\"]).lower() for b in BUILDERS))", "                  )",
     "tests.test_slots", "the builder's own review counts as independent"),
    ("S03", "empire/slots.py", "        return \"SATISFIED\" if r.get(\"result\") == \"GREEN\" else \"WAITING_ON_PRODUCT_WRITER\"", "        return \"SATISFIED\"",
     "tests.test_slots", "a red product gate reported as a filled slot"),
    ("I01", "scripts/intake_uploads.py", "            if absent:\n                raise PartialUploadSet(", "            if False:\n                raise PartialUploadSet(",
     "tests.test_intake_script", "an intake over a partial upload set silently drops indexed evidence"),
    ("W01", "empire/journeys.py", '    resolved = {r.get("resolves") for r in state["rulings"] if r.get("status") == "CURRENT" and r.get("resolves")}',
     "    resolved = set()", "tests.test_twins", "a question a CURRENT ruling resolved keeps asking the Founder"),
    ("W02", "empire/status_model.py", '        connected = g.get("connectionState") == "CONNECTED"',
     '        connected = g.get("connectionState") == "CONNECTED" or _adapter_present(sid)', "tests.test_twins", "an adapter's existence reported as a connection"),
    ("W03", "empire/journeys.py", '              "accept are still not delivered.", "OBSERVED", "gates") if not conn else',
     '              "accept are still not delivered.", "OBSERVED", "gates") if True else', "tests.test_twins",
     "the brief says every gate is contract-only while a gate is connected"),
    ("W04", "empire/status_model.py", '"No. Independent review is %s; only builder verification exists."', '"Yes. Independent review is %s."',
     "tests.test_twins", "independent review claimed while it is pending"),
    ("A01", "empire/transport.py", '    return {"state": "REFUSED", "by": "TRANSPORT", "delivered": False,\n            "reasons": ["REQUESTER_UNAUTHENTICATED',
     '    return _deliver(gate, request, registry, kernel, replay, grants)\n    return {"reasons": ["REQUESTER_UNAUTHENTICATED',
     "tests.test_transport", "an unsigned request (only a claim about its sender) is delivered"),
    ("A02", "empire/transport.py", '    if (wrapper["request"].get("requester") or {}).get("systemId") != signer:', "    if False:",
     "tests.test_transport", "a registered key signs a request claiming to come from someone else"),
    ("A03", "empire/transport.py", "    verdict = edgegate.evaluate(gate, request, registry, _register_decisions(), replay, grants)",
     '    verdict = edgegate.evaluate(gate, request, registry, request.get("decisions") or {}, replay, grants)',
     "tests.test_transport", "Founder decisions taken from the request instead of the committed register"),
    ("A04", "empire/census.py", '        if rec.get("_file") and rec["_file"] != "%s.json" % rec.get("system"):   # evidence is bound to its own file',
     "        if False:", "tests.test_attacks", "connection evidence filed under another system's name is accepted"),
    ("A05", "empire/census.py", '                filed["externalBlockers"].append("CONNECTION_EVIDENCE_UNREADABLE: %s" % rec["_unreadable"])',
     "                pass", "tests.test_attacks", "unreadable connection evidence disappears silently"),
    ("S04", "empire/slots.py", '        return "SATISFIED" if r and r.get("artifactSha256") and r.get("identity") else "WAITING_ON_PRODUCT_WRITER"',
     '        return "SATISFIED" if r else "WAITING_ON_PRODUCT_WRITER"', "tests.test_slots", "a bridge port claims READY without its artifact identity"),
    ("S05", "empire/slots.py", '        return "SATISFIED" if os.path.isdir(d) and any(n.endswith(".json") for n in os.listdir(d)) else "EXTERNAL_PENDING"',
     '        return "SATISFIED" if os.path.isdir(d) else "EXTERNAL_PENDING"', "tests.test_slots", "an empty adapter folder counts as configured credentials"),
    ("R01", "empire/transport.py", '            if spec["kind"] == "READ":', '            if spec["kind"] in ("READ", "WRITE"):',
     "tests.test_reveal_secret", "the transport gains a write path: a Founder-decided write such as mind.reveal_secret becomes deliverable"),
]


def run_tests(root, module):
    p = subprocess.run([sys.executable, "-m", "unittest", module], cwd=root, capture_output=True, text=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=600)
    return p.returncode == 0 and "\nOK" in p.stderr


def copy_tree(dst):
    for name in ("empire", "tests", "scripts", "data", "state", "docs", "cockpit", "founder-kit", "vendor"):  # vendor: the kernel (§010)
        shutil.copytree(os.path.join(ROOT, name), os.path.join(dst, name),
                        ignore=shutil.ignore_patterns("__pycache__"))


def main():
    only = sys.argv[1:]
    from empire.harness import unknown_selection
    unknown = unknown_selection(only, [m[0] for m in MUTANTS])
    if unknown:                                   # refuse before doing anything (no baseline, no copies)
        print("MUTATION RUN INVALID: unknown mutants %s" % unknown)
        return 2
    base = tempfile.mkdtemp(prefix="t1-mut-")
    results = {}
    try:
        clean = os.path.join(base, "clean")
        copy_tree(clean)
        modules = sorted({m[4] for m in MUTANTS if not only or m[0] in only})
        for mod in modules:
            if not run_tests(clean, mod):
                print("BASELINE NOT GREEN for %s: nothing is counted" % mod)
                return 2
        for mid, rel, anchor, repl, mod, what in MUTANTS:
            if only and mid not in only:
                continue
            work = os.path.join(base, mid)
            shutil.copytree(clean, work)
            path = os.path.join(work, rel)
            with open(path, encoding="utf-8") as f:
                src = f.read()
            if src.count(anchor) != 1:
                results[mid] = "NOT_APPLIED"
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(src.replace(anchor, repl))
                try:
                    compile(src.replace(anchor, repl), path, "exec")
                except SyntaxError:
                    results[mid] = "INVALID_SYNTAX"          # a mutant that does not compile proves nothing
                else:
                    results[mid] = "SURVIVED" if run_tests(work, mod) else "KILLED"
            print("%s %-11s %-22s %s" % (mid, results[mid], mod, what))
            shutil.rmtree(work, ignore_errors=True)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    killed = sum(1 for v in results.values() if v == "KILLED")
    print("MUTATION: %d/%d KILLED" % (killed, len(results)))
    return 0 if killed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
