import json
import os
import re
import subprocess
import sys
import unittest

from empire.state import build_state
from empire.truth import EXPERIMENT_MATURITY

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = build_state()


class LabTests(unittest.TestCase):
    def test_lab_evidence_points_at_real_tests(self):
        for x in S["lab"]["experiments"]:
            self.assertIn(x["maturity"], EXPERIMENT_MATURITY)
            for ev in x["evidence"]:
                if ev.startswith("tests/"):
                    path, name = ev.split("::")
                    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                        self.assertRegex(f.read(), r"def %s\(" % re.escape(name), ev)

    def test_tested_maturity_needs_test_evidence(self):
        for x in S["lab"]["experiments"]:
            if EXPERIMENT_MATURITY.index(x["maturity"]) >= EXPERIMENT_MATURITY.index("X2_SIMULATED"):
                self.assertTrue(any(ev.startswith("tests/") for ev in x["evidence"]), x["id"])

    def test_every_truth_card_is_complete(self):
        for x in S["lab"]["experiments"]:
            self.assertEqual(set(x["truthCard"]), {"works", "simulated", "missing", "tested", "failed", "mayEnable",
                                                   "mustNotClaim"})

    def test_incident_regressions_exist(self):
        for i in S["incidents"]:
            if i["regression"].startswith("tests/"):
                path, name = i["regression"].split("::")
                with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                    self.assertRegex(f.read(), r"def %s\(" % re.escape(name), i["id"])


class Track2LaneTests(unittest.TestCase):
    def test_track2_lane_blocks_without_pins(self):
        t = S["track2Intake"]
        self.assertEqual(t["verdict"], "VERIFIED_IN_PART / NOT_YET_ADOPTABLE")
        self.assertTrue(t["checks"]["tests"].startswith("PARTIAL"))     # suite run as evidence; gate still not reproducible
        self.assertEqual(t["checks"]["packageSha256"], "VERIFIED")

    def test_overlap_is_undecided_not_merged(self):
        for o in S["track2Intake"]["overlap"]:
            self.assertTrue(o["classification"].startswith("UNDECIDED"))
            self.assertTrue(o["track2Present"], o)
            self.assertTrue(os.path.exists(os.path.join(ROOT, o["track1"])), o)


class FeedQueueTests(unittest.TestCase):
    Q = {q["id"]: q for q in S["feedQueue"]}

    def test_founder_order_is_kept(self):
        self.assertEqual([q["id"] for q in S["feedQueue"]][:5], ["1.1", "1.2", "2.2", "4.1", "2.3"])   # FR-T1-026
        self.assertTrue(S["missingQueue"][0]["system"].startswith("1.1 LION-BRAND-STUDIOS-MASTER-ARCHIVE"))

    def test_statuses_come_from_machine_state(self):
        q = self.Q
        self.assertEqual(q["1.1"]["status"], "MISSING")
        self.assertEqual(q["2.1"]["status"], "PRESENT_NEWER_PENDING")
        self.assertEqual(q["2.7"]["status"], "MISSING")                  # Captain only inside MIND's bundle
        self.assertEqual(q["4.1"]["status"], "MISSING")                  # V3.1 checksum still pending
        self.assertEqual(q["5.1"]["status"], "PRESENT")

    def test_prose_registered_is_not_present(self):
        for sid in ("3.2", "3.3"):
            self.assertEqual(self.Q[sid]["status"], "REGISTERED_FROM_CHAT")

class DerivationTests(unittest.TestCase):
    def test_derivation_is_deterministic(self):
        self.assertEqual(json.dumps(build_state(), sort_keys=True), json.dumps(S, sort_keys=True))

    def test_committed_derived_files_match_evidence(self):
        p = subprocess.run([sys.executable, "scripts/build_state.py", "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_cockpit_is_honest(self):
        with open(os.path.join(ROOT, "cockpit", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("Offline snapshot", html)
        connected = sorted(sid for sid, g in S["gates"].items() if g.get("connectionState") == "CONNECTED")   # derived, never stale prose
        self.assertIn(("Connected (recorded, read-only): %s." % ", ".join(connected)) if connected else "No two systems are connected yet", html)
        self.assertNotRegex(html, r'class="chip[^"]*">(Connected|Live|Online|Verified|Ready)<')
        # §066: exactly one inline data block and one inline script; nothing loaded, nothing sent, nothing stored
        self.assertEqual(html.count("<script"), 2)
        self.assertNotRegex(html, r"<script[^>]*\bsrc=")
        for banned in ("fetch(", "XMLHttpRequest", "WebSocket", "localStorage", "sendBeacon", "eval("):
            self.assertNotIn(banned, html)

    def test_search_index_covers_the_state_and_claims_nothing_live(self):
        import json as _json
        from empire.cockpit import search_index
        idx = search_index(S)
        ids = {r["id"] for r in idx}
        self.assertTrue(set(S["systems"]) <= ids and {r["id"] for r in S["rulings"]} <= ids)
        self.assertFalse([r for r in idx if r["state"] in ("CONNECTED", "LIVE", "ONLINE")])
        # every example the search box suggests must find something (a hint that leads nowhere is a false claim)
        with open(os.path.join(ROOT, "cockpit", "index.html"), encoding="utf-8") as f:
            hint = f.read().split('placeholder="Try: ', 1)[1].split('"', 1)[0]
        for term in [t.strip().lower() for t in hint.split(",")]:
            self.assertTrue([r for r in idx if term in (r["t"] + " " + r["id"] + " " + r["title"] + " " + r["state"] + " " + r["text"]).lower()], term)
        with open(os.path.join(ROOT, "cockpit", "index.html"), encoding="utf-8") as f:
            html = f.read()
        blob = html.split('id="search-index">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(len(_json.loads(blob.replace("<\\/", "</"))), len(idx))

    def test_no_secrets_or_scratch_paths_in_evidence(self):
        pat = re.compile(r"(BEGIN [A-Z ]*PRIVATE KEY|api[_-]?key\s*[:=]|/tmp/track1-intake-|sk-[A-Za-z0-9]{20})", re.I)
        for base in ("data", "state", "docs", "cockpit"):
            for dp, _, fs in os.walk(os.path.join(ROOT, base)):
                for fn in fs:
                    with open(os.path.join(dp, fn), encoding="utf-8", errors="replace") as f:
                        self.assertIsNone(pat.search(f.read()), os.path.join(dp, fn))

    def test_state_derivation_leaves_no_file_open(self):
        # ResourceWarning is ignored by default (M39 first SURVIVED because of that): enable it, record it, and also
        # catch the unraisable path for objects freed during garbage collection.
        import gc
        import sys as _sys
        import warnings
        from empire.census import load_inputs
        seen, old = [], _sys.unraisablehook
        _sys.unraisablehook = lambda u: seen.append(u.exc_value)
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", ResourceWarning)
                load_inputs()
                build_state()
                gc.collect()
        finally:
            _sys.unraisablehook = old
        leaks = [str(w.message) for w in caught if issubclass(w.category, ResourceWarning)]
        leaks += [str(x) for x in seen if isinstance(x, ResourceWarning)]
        self.assertEqual(leaks, [])

    def test_rulings_are_exact_wording_with_ids(self):
        ids = [r["id"] for r in S["rulings"]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in S["rulings"]:
            self.assertTrue(r["wording"] and r["status"] in ("CURRENT", "SUPERSEDED"))

    def test_reproductions_ran_on_unmoved_source_and_only_green_ones_admit(self):
        for k, r in S["reproductions"].items():
            self.assertTrue(r["sourceUnchanged"], k)
            if r["result"] == "GREEN":
                self.assertGreater(r["ran"], 0, k)       # green needs something run; a red run is recorded red either way
                # (the text-marker parser counts a verifier only when it succeeds: CyberKidz ran 972 s and ended RED, ran=0)
        for sid, s in S["systems"].items():
            for c in s["candidates"]:
                if c["identityKey"] == s.get("admitted"):
                    self.assertIn(c["reproduced"], ("GREEN", "PORTABLE_VERIFICATION_CARRIER"), sid)   # an accepted battery
                    if c["reproduced"] == "PORTABLE_VERIFICATION_CARRIER":                          # FR-T1-039: full proof
                        rk = next(k for k, v in S["reproductions"].items() if v.get("commit") != c["commit"]
                                  and (v.get("carrier") or {}).get("frozenProductCommit") == c["commit"])
                        car = S["reproductions"][rk]["carrier"]
                        self.assertTrue(car["byteIdentity"] and car["sourceStability"] and car["recoveryVerify"], sid)
                if c["reproduced"] == "NOT_GREEN":
                    self.assertNotEqual(c["identityKey"], s.get("admitted"), sid)     # a red battery never admits
        w = S["reproductions"]["whiteboxx-pre-external-01"]
        self.assertEqual((w["result"], w["gateDetail"]["failed"]),
                         ("NOT_GREEN", ["test_ops_instruments.py", "test_ops_manifest.py"]))    # the /tmp/dispose finding


if __name__ == "__main__":
    unittest.main()


class TimelineTests(unittest.TestCase):
    """§067: a machine-readable timeline where every event's date comes from evidence."""
    T = S["timeline"]

    def test_every_event_is_dated_by_evidence(self):
        for e in self.T:
            self.assertRegex(e["at"], r"^\d{4}-\d{2}-\d{2}", e)

    def test_event_kinds_cover_the_directive(self):
        kinds = {e["event"] for e in self.T}
        for k in ("CANDIDATE_FROZEN", "FOUNDER_RULING", "PASSPORT_PROBE", "BATTERY_REPRODUCED", "INTAKE_RUN",
                  "TRACK2_SUITE_VERIFIED"):
            self.assertIn(k, kinds)
        self.assertEqual(sum(1 for e in self.T if e["event"] == "FOUNDER_RULING"), len(S["rulings"]))

    def test_undated_evidence_is_never_given_a_date(self):
        import copy
        from empire.census import load_inputs
        from empire.fabric import timeline
        inp = load_inputs()
        inp = copy.deepcopy(inp)
        for r in inp["repro"].values():
            r.pop("at", None)
        self.assertFalse([e for e in timeline(inp) if e["event"] == "BATTERY_REPRODUCED"])

    def test_timeline_is_ordered(self):
        self.assertEqual(self.T, sorted(self.T, key=lambda e: (e["at"], e["what"])))
