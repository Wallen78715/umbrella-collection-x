"""TRUTH STATES AND TRUTH LAWS (Track-1 directive §011, §051, §079, §108).

Everything in the Empire carries an explicit state from one of these vocabularies. No green/yellow/red.
The laws are executable: `forbid_strengthening` is the single chokepoint every presentation layer goes through.
"""

CAPABILITY_STATES = (
    "VERIFIED", "IMPLEMENTED", "PARTIAL", "PROTOTYPE", "SIMULATED", "NOT_IMPLEMENTED",
    "ARTIFACT_MISSING", "BLOCKED_EXTERNAL", "CANON_REQUIRED", "DEFERRED", "UNKNOWN", "REPORTED",
)
# REPORTED is added by Track 1: a claim that exists only because another record (prose, a registry built by a different
# line) says so. It is never promoted without Track-1 machine evidence.

EXTERNAL_STATES = ("NOT_CONFIGURED", "CONFIGURED", "CONNECTED", "VERIFIED", "UNAVAILABLE", "ERROR", "EXPIRED")

EXPERIMENT_MATURITY = ("X0_IDEA", "X1_CONTRACT", "X2_SIMULATED", "X3_FUNCTIONAL_PROTOTYPE", "X4_TESTED",
                       "X5_HOSTILE_TESTED", "X6_GRADUATION_CANDIDATE", "X7_FOUNDATION")

READINESS_DIMENSIONS = ("TECHNOLOGY", "PRODUCT", "CONTENT", "SAFETY", "PRIVACY", "SECURITY", "LEGAL_IP", "PLATFORM",
                        "HARDWARE", "MANUFACTURING", "COMMERCIAL", "EXTERNAL_PARTNERS", "INDEPENDENT_ASSURANCE",
                        "FEDERATION")
READINESS_VALUES = ("NOT_ASSESSED", "NONE", "BUILDER_TESTED", "PARTIAL", "BLOCKED", "NOT_APPLICABLE",
                    "INDEPENDENTLY_REVIEWED", "READY")

# Epistemic strength at the Empire boundary, weakest first. A presentation may keep or weaken a strength, never raise it.
EPISTEMIC = ("UNKNOWN", "CONFLICTED", "SIMULATED", "HYPOTHESIS", "PROPOSAL", "MODEL_OUTPUT", "REPORTED",
             "OBSERVED", "VERIFIED_EVIDENCE", "FOUNDER_DECISION")
_RANK = {s: i for i, s in enumerate(EPISTEMIC)}

TRUTH_LAWS = (
    ("UNKNOWN", "FACT"), ("MISSING", "FALSE"), ("CONNECTED", "AUTHORIZED"), ("AUTHORIZED", "READY"),
    ("READY", "SAFE"), ("SIMULATED", "REAL"), ("MODEL OUTPUT", "EVIDENCE"), ("COUNTERFACTUAL", "CANON"),
    ("PROSE", "REPOSITORY"), ("STALE", "CURRENT"), ("SHARED UNIVERSE", "SHARED DATABASE"),
    ("SHARED IDENTITY", "SHARED PERMISSION"), ("AI RECOMMENDATION", "HUMAN DECISION"), ("EXECUTION", "SUCCESS"),
)


class TruthViolation(Exception):
    """Raised whenever something would be presented as stronger than its source supports."""


def rank(state):
    if state not in _RANK:
        raise TruthViolation("unknown epistemic state %r" % (state,))
    return _RANK[state]


def forbid_strengthening(source_state, presented_state, who="presenter"):
    """Law: a relay (Captain, cockpit, UMBRELLA) may never present a claim stronger than its source."""
    if rank(presented_state) > rank(source_state):
        raise TruthViolation("%s tried to strengthen %s into %s" % (who, source_state, presented_state))
    return presented_state


# Only these producers may originate these strengths. MIND (a model) can never originate evidence or a decision.
ORIGINATION_CEILING = {
    "MIND": "MODEL_OUTPUT",
    "CAPTAIN_MIND": "MODEL_OUTPUT",
    "WHITEBOXX": "VERIFIED_EVIDENCE",
    "FOUNDER": "FOUNDER_DECISION",
    "TRACK1_INTAKE": "OBSERVED",
    "TRACK2_REPORT": "REPORTED",
}


def originate(producer, state):
    ceiling = ORIGINATION_CEILING.get(producer)
    if ceiling is None:
        raise TruthViolation("producer %r has no origination ceiling: it may not originate claims" % (producer,))
    if rank(state) > rank(ceiling):
        raise TruthViolation("%s may originate at most %s, not %s" % (producer, ceiling, state))
    return {"producer": producer, "state": state}
