"""OPERATIONAL COST (§078): model inference, cloud calls, storage, telemetry, realtime AI — per system, from evidence.

A cost state is only as strong as its evidence: NONE_OBSERVED means the system's own passport or probe shows no such
use, which is not the same as 'free' (hardware, people and hosting are not measured here). No evidence -> UNKNOWN.
"""
DIMENSIONS = ("MODEL_INFERENCE", "CLOUD_CALLS", "STORAGE", "TELEMETRY", "REALTIME_AI")
VALUES = ("NONE_OBSERVED", "LOCAL", "METERED", "UNKNOWN")


def _row(values, evidence, deterministic_local=None):
    assert set(values) == set(DIMENSIONS) and all(v in VALUES for v in values.values())
    return {"dimensions": values, "evidence": evidence, "localDeterministic": deterministic_local}


def cost_states(inp, systems):
    out = {}
    unknown = {d: "UNKNOWN" for d in DIMENSIONS}
    p = inp["facts"].get("MIND@v31c2", {}).get("passport", {})
    mind_probe_ok = any((c.get("lastProbe") or {}).get("laws", {}).get("modelProviderNotConfigured")
                        for c in systems.get("MIND", {}).get("candidates", []))
    cap_probe = next((c.get("lastProbe") for c in systems.get("CAPTAIN_MIND", {}).get("candidates", [])
                      if (c.get("lastProbe") or {}).get("state") == "VERIFIED"), None)
    for sid, s in systems.items():
        if sid == "MIND" and p:
            none_metered = str(p.get("cost_state", "")).startswith("none metered") and mind_probe_ok
            local_only = p.get("network_boundary", {}).get("workstation_binds") == ["127.0.0.1"]
            out[sid] = _row({"MODEL_INFERENCE": "NONE_OBSERVED" if none_metered else "UNKNOWN",
                             "CLOUD_CALLS": "NONE_OBSERVED" if local_only else "UNKNOWN",
                             "STORAGE": "LOCAL" if "this machine" in str(p.get("data_boundary")) else "UNKNOWN",
                             "TELEMETRY": "NONE_OBSERVED" if "nothing is sent elsewhere" in str(p.get("data_boundary")) else "UNKNOWN",
                             "REALTIME_AI": "NONE_OBSERVED" if p.get("external_state", {}).get("layer_iii") == ["OFF"] else "UNKNOWN"},
                            ["passport cost_state: %s" % p.get("cost_state"), "probe law modelProviderNotConfigured held",
                             "passport workstation_binds %s" % p.get("network_boundary", {}).get("workstation_binds"),
                             "passport data_boundary: %s" % p.get("data_boundary")], deterministic_local=none_metered)
        elif sid == "CAPTAIN_MIND" and cap_probe:
            det = bool((cap_probe.get("laws") or {}).get("deterministicBrainOnly"))
            out[sid] = _row({"MODEL_INFERENCE": "NONE_OBSERVED" if det else "UNKNOWN",
                             "CLOUD_CALLS": "UNKNOWN",        # Captain says 'no egress' because its BUILD environment had none
                             "STORAGE": "LOCAL", "TELEMETRY": "UNKNOWN",
                             "REALTIME_AI": "NONE_OBSERVED" if det else "UNKNOWN"},
                            ["probe law deterministicBrainOnly held (%s)" % cap_probe.get("at"),
                             "Captain reports external_network BLOCKED EXTERNAL because its build environment had no "
                             "egress: that is not a design property, so cloud calls stay UNKNOWN",
                             "status() stores under its own root directory"], deterministic_local=det)
        else:
            out[sid] = _row(dict(unknown), ["no cost evidence in any supplied artifact"])
    out["TRACK1_EMPIRE"] = _row({"MODEL_INFERENCE": "NONE_OBSERVED", "CLOUD_CALLS": "NONE_OBSERVED", "STORAGE": "LOCAL",
                                 "TELEMETRY": "NONE_OBSERVED", "REALTIME_AI": "NONE_OBSERVED"},
                                ["tests/test_cost.py::test_track1_makes_no_network_or_model_calls scans empire/ and scripts/",
                                 "state is files in this repository"], deterministic_local=True)
    return out
