"""FOUNDER COCKPIT (§031, §032, §066, §081): a self-contained HTML page rendered from the derived state only.

It is an OFFLINE SNAPSHOT and says so on its first line. It never shows a live status it cannot know.
"""
import json
from html import escape as e

from .journeys import founder_brief, founder_decisions
from .query import ask
from .campaigns import run_all
from .customs import all_reports

QUESTIONS = ("Where is Captain used?", "Which products depend on MIND?", "What still lacks independent assurance?",
             "Which systems share My Lion?")


def _answer_text(a):
    if "owners" in a:
        return "Owned by %s. Mentioned by %s. May be asked by contract by %s." % (
            ", ".join(a["owners"]) or "nobody", ", ".join(a["mentionedBy"]) or "nobody",
            ", ".join(a["mayRequestByContract"]) or "nobody")
    if "byContract" in a:
        return "By contract: %s. Also pinned by the Track-2 line: %s." % (", ".join(a["byContract"]) or "none",
                                                                         "yes" if a["pinnedByTrack2"] else "no")
    systems = a.get("systems")
    if isinstance(systems, dict):                  # counts per system (e.g. what still needs external assets)
        return ", ".join("%s (%d)" % kv for kv in sorted(systems.items())) + "."
    if isinstance(systems, list):
        return ", ".join(systems) + (". " + a["note"] if a.get("note") else ".")
    return a.get("answer") or "No answer from machine state."

STATE_LABEL = {"OBSERVED": "Observed", "UNKNOWN": "Unknown", "REPORTED": "Reported", "MODEL_OUTPUT": "Model output"}


def _sentence(q):
    q = q.lower().replace("i ", "I ")
    return q[0].upper() + q[1:]


CSS = """.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:.8rem}.card{border:1px solid #ccc;border-radius:8px;padding:.7rem}.unk{color:#8a4b00}

:root{box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px);
--paper:#F5F6F3;--ink:#1B2A41;--muted:#5E6878;--rule:#D5D9D0;--gold:#B7862A;--gold-soft:#F3E7C9;--brick:#A4442F;
--card:#FFFFFF;--chip:#E8EBE4;--missing:#EDEFEA}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--paper:#141B26;--ink:#E7EAF0;--muted:#9AA4B5;
--rule:#2C3646;--gold:#D9A94A;--gold-soft:#3A3120;--brick:#E07A62;--card:#1B2431;--chip:#263041;--missing:#1F2835}}
:root[data-theme="dark"]{--paper:#141B26;--ink:#E7EAF0;--muted:#9AA4B5;--rule:#2C3646;--gold:#D9A94A;--gold-soft:#3A3120;
--brick:#E07A62;--card:#1B2431;--chip:#263041;--missing:#1F2835}
html{scroll-padding-top:env(safe-area-inset-top,0px)}*,*::before,*::after{box-sizing:inherit}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 "Atkinson Hyperlegible",system-ui,-apple-system,
"Segoe UI",sans-serif}
h1,h2,h3{font-family:"Bricolage Grotesque","Atkinson Hyperlegible",system-ui,sans-serif;line-height:1.15;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 64px}
.notice{border-left:4px solid var(--muted);padding:8px 14px;color:var(--muted);font-size:15px;margin-bottom:28px}
header h1{font-size:clamp(34px,6vw,58px);font-weight:800;letter-spacing:-.02em}
header p{color:var(--muted);max-width:62ch;margin:10px 0 0}
.needs{margin:40px 0 56px}.needs h2{font-size:28px;margin-bottom:6px}.needs>p{color:var(--muted);margin:0 0 18px}
.decisions{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}
.decision{background:var(--gold-soft);border:2px solid var(--gold);border-radius:14px;padding:18px}
.decision .cat{font-size:14px;color:var(--muted)}.decision h3{font-size:19px;margin:6px 0 10px;font-weight:700}
.decision .meanwhile{font-size:15px;color:var(--muted);margin:0}
.q{display:grid;grid-template-columns:minmax(180px,260px) 1fr;gap:24px;padding:22px 0;border-top:1px solid var(--rule)}
.q h2{font-size:22px;position:sticky;top:calc(env(safe-area-inset-top,0px) + 12px);align-self:start}
.q ul{list-style:none;margin:0;padding:0}.q li{padding:6px 0;display:flex;gap:12px;align-items:baseline}
.chip{flex:none;font-size:13px;background:var(--chip);border-radius:999px;padding:1px 10px;color:var(--muted)}
.chip.unknown{background:transparent;border:1px dashed var(--muted)}
.synth{margin:8px 0 0;font-size:15px;color:var(--muted)}
section.block{margin-top:56px}section.block>h2{font-size:26px;margin-bottom:6px}section.block>p{color:var(--muted);margin:0 0 16px;max-width:70ch}
.scroll{overflow-x:auto;border:1px solid var(--rule);border-radius:10px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:15px;min-width:760px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--rule);vertical-align:top}th{font-weight:700}
tr.missing td{background:repeating-linear-gradient(135deg,var(--missing) 0 8px,transparent 8px 16px);color:var(--muted)}
code{font-size:13px;word-break:break-all}
.inc{border-left:4px solid var(--rule);padding:6px 0 6px 14px;margin:10px 0}.inc.HIGH{border-color:var(--brick)}
.inc.MEDIUM{border-color:var(--gold)}.inc b{font-weight:700}
details{background:var(--card);border:1px solid var(--rule);border-radius:10px;padding:12px 16px;margin:10px 0}
summary{cursor:pointer;font-weight:700}summary:focus-visible,a:focus-visible{outline:3px solid var(--gold);outline-offset:3px}
dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;font-size:15px;margin:12px 0 0}dt{color:var(--muted)}dd{margin:0}
pre.mermaid{background:var(--card);border:1px solid var(--rule);border-radius:10px;padding:16px;overflow-x:auto}
footer{margin-top:56px;color:var(--muted);font-size:14px}
@media (max-width:720px){.q{grid-template-columns:1fr;gap:8px}.q h2{position:static}}
"""


def search_index(state):
    """§066: everything the Founder can search, as plain records; each carries its state as recorded, nothing live."""
    idx = []
    for sid, s in state["systems"].items():
        idx.append({"t": "System", "id": sid, "title": s["name"], "state": s.get("admittedCandidate") and "Admitted (contract only)"
                    or ("Artifact missing" if not s["candidates"] else "Not admitted"), "text": s["role"]})
    for c in state["capabilities"]:
        idx.append({"t": "Capability", "id": c["capabilityId"], "title": c["description"][:120], "state": c["state"],
                    "text": c["owner"]})
    for i in state["incidents"]:
        idx.append({"t": "Incident", "id": i["id"], "title": i["summary"][:160], "state": i["severity"] +
                    (" (answered by %s)" % i["answeredBy"] if i.get("answeredBy") else ""), "text": i["kind"]})
    for r in state["rulings"]:
        idx.append({"t": "Ruling", "id": r["id"], "title": r["wording"][:160], "state": r["status"], "text": r["scope"]})
    for q in state["feedQueue"]:
        idx.append({"t": "Needed", "id": q["id"], "title": q["title"], "state": q["status"], "text": q["detail"]})
    for x in state["lab"]["experiments"]:
        idx.append({"t": "Experiment", "id": x["id"], "title": x["title"], "state": x["maturity"], "text": x["family"]})
    for kind, v in sorted((state.get("assets") or {}).get("captain", {}).items()):
        idx.append({"t": "Captain asset", "id": "captain." + kind, "title": "Captain %s" % kind, "state": v["state"],
                    "text": v.get("why", "")})
    for sid, c in sorted((state.get("cost") or {}).items()):
        idx.append({"t": "Cost", "id": "cost." + sid, "title": "Running cost of %s" % sid,
                    "state": ", ".join("%s %s" % (k.lower().replace("_", " "), v) for k, v in c["dimensions"].items()),
                    "text": "local deterministic" if c.get("localDeterministic") else ""})
    return idx


SEARCH_JS = r"""
(function(){
  var idx = JSON.parse(document.getElementById('search-index').textContent);
  var q = document.getElementById('q'), out = document.getElementById('results'), n = document.getElementById('count');
  function esc(s){ return String(s).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  q.addEventListener('input', function(){
    var terms = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) { out.innerHTML = ''; n.textContent = ''; return; }
    var hits = idx.filter(function(r){
      var hay = (r.t + ' ' + r.id + ' ' + r.title + ' ' + r.state + ' ' + r.text).toLowerCase();
      return terms.every(function(t){ return hay.indexOf(t) !== -1; });
    });
    n.textContent = hits.length ? hits.length + (hits.length === 1 ? ' match' : ' matches') + (hits.length > 50 ? ', first 50 shown' : '')
                                : 'No matches. Unknown stays unknown: nothing here was guessed.';
    out.innerHTML = hits.slice(0, 50).map(function(r){
      return '<li><span class="chip">' + esc(r.t) + '</span><span><b>' + esc(r.id) + '</b> ' + esc(r.title) +
             ' <span style="color:var(--muted)">(' + esc(r.state) + ')</span></span></li>';
    }).join('');
  });
})();
"""


def collection_section(state):
    """COLLECTION-X §030: product cards with their unknowns, the decision inbox, radar findings, the market ladder, what
    expires next, and headline sentences that carry their claim tags -- nothing simplified hides what is UNKNOWN."""
    from . import command_center, knowledge, present
    stamps = [str(state["snapshot"]["latestEvent"])] + [(g.get("connection") or {}).get("at") for g in state["gates"].values()] \
        + [(c.get("lastProbe") or {}).get("at") for s in state["systems"].values() for c in s["candidates"]]
    times = [knowledge._t(x if len(x) > 10 else x[:10] + "T00:00:00Z") for x in stamps if x]
    import time as _time
    asof = max(t for t in times if t is not None)                        # freshness judged AS OF the latest recorded evidence: deterministic
    latest = _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime(asof))
    m = state["collectionMap"]["products"]
    o = ['<section class="block"><h2>The Collection</h2><p>One card per product. Every field is a value with its source or UNKNOWN with its reason; '
         'the unknowns are listed on the card, never hidden.</p><div class="cards">']
    for sid, c in m.items():
        idv = c["identity"].get("value") or {}
        o.append('<div class="card"><h3>%s</h3><p>%s</p><p>admission: <b>%s</b> · connection: <b>%s</b> · identity: <code>%s</code></p>'
                 '<p class="unk">UNKNOWN (%d): %s</p></div>' % (e(sid), e((c["role"].get("value") or {}).get("role") or c["role"].get("why", "")),
                 e(str(c["admission"].get("value"))), e(str((c["interfaces"].get("value") or {}).get("connectionState") or c["interfaces"].get("why"))),
                 e(str(idv.get("commit") or "UNKNOWN")[:12]), len(c["unknowns"]), e(", ".join(c["unknowns"]) or "none")))
    o.append('</div><h3>Undeclared</h3><ul>%s</ul>' % "".join("<li>%s: %s -- %s</li>" % (e(k), e(v["state"]), e(v["why"])) for k, v in state["collectionMap"]["undeclared"].items()))
    o.append('<h3>Decision inbox</h3><ul>%s</ul>' % "".join("<li>%s (%s)</li>" % (e(q["question"]), e(str(q.get("status") or q.get("state") or q.get("category") or "OPEN"))) for q in state.get("openQuestions") or []) or "<li>nothing waits on the Founder</li>")
    r = state["radar"]
    o.append('<h3>Radar (%d findings; changes nothing)</h3><ul>%s</ul>' % (len(r["findings"]), "".join("<li><b>%s</b> %s -- %s</li>" % (e(f["kind"]), e(f["subject"][:60]), e(f["evidence"][:90])) for f in r["findings"][:12])))
    mk = state["market"]["capabilities"]
    counts = {}
    for v in mk.values():
        counts[v["top"]] = counts.get(v["top"], 0) + 1
    o.append('<h3>Capability market</h3><p>%s. PROVEN needs independent verification: %d capabilities have it.</p>'
             % (e(", ".join("%s %d" % (k, n) for k, n in sorted(counts.items()))), sum(1 for v in mk.values() if v["top"] == "PROVEN")))
    ex = command_center.expires_next(state, asof)["next"][:5]
    o.append('<h3>What expires next</h3><ul>%s</ul>' % "".join("<li>%s: %s</li>" % (e(x["claim"]), e(x["expiresAt"])) for x in ex))   # dates only: deterministic
    heads = [c["id"] for c in state["claims"] if c["kind"] in ("connection", "review") and (c["facts"].get("connectionState") == "CONNECTED" or c["id"] == "review:MIND")]
    o.append('<h3>Headlines, with their tags (freshness as of the snapshot, %s)</h3><ul>%s</ul></section>'
             % (e(latest[:19]), "".join("<li>%s</li>" % e(s["text"]) for s in present.compose(state, heads, asof)["sentences"])))
    return "".join(o)


def render(state):
    brief = founder_brief(state)
    decisions = founder_decisions(state)
    snap = state["snapshot"]
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
           '<title>Lion Brand Studios — Empire cockpit</title>',
           '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
           '<link href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=Bricolage+Grotesque:wght@700;800&display=swap" rel="stylesheet">',
           '<style>%s</style></head><body><div class="wrap">' % CSS]
    out.append('<div class="notice">Offline snapshot. Latest recorded event %s. This page shows what Track 1 verified; '
               'it cannot tell you what is live right now. Evidence digest <code>%s</code>.</div>'
               % (e(str(snap["latestEvent"])[:10]), e(snap["evidenceDigest"][:16])))
    connected = sorted(sid for sid, g in state["gates"].items() if g.get("connectionState") == "CONNECTED")
    out.append('<header><h1>Where the Empire stands</h1><p>%d systems on the roster, %d with a verified artifact. %s '
               'Every line below says how it is known.</p></header>'
               % (len(state["systems"]), sum(1 for s in state["systems"].values() if s["candidates"]),
                  ("Connected (recorded, read-only): %s." % ", ".join(connected)) if connected else "No two systems are connected yet."))
    out.append(collection_section(state))
    out.append('<section class="block" style="margin-top:28px" aria-labelledby="search-h"><h2 id="search-h">Search the '
               'portfolio</h2><p>Systems, capabilities, incidents, rulings, what is still needed and experiments, as recorded '
               'in this snapshot.</p><label for="q" style="display:block;margin-bottom:6px">Search</label>'
               '<input id="q" type="search" autocomplete="off" placeholder="Try: Captain, CANON_REQUIRED, WHITEBOXX" '
               'style="width:100%%;max-width:560px;font:inherit;padding:10px 12px;border:1px solid var(--rule);'
               'border-radius:10px;background:var(--card);color:var(--ink)"><p id="count" aria-live="polite" '
               'style="color:var(--muted);margin:10px 0 0"></p><div class="q" style="border:0;padding-top:6px;'
               'grid-template-columns:1fr"><ul id="results"></ul></div></section>')
    out.append('<section class="needs" aria-labelledby="needs"><h2 id="needs">Needs you</h2><p>Only decisions that need '
               'human authority. Track 1 keeps building on the safe choice shown until you answer.</p><div class="decisions">')
    if not decisions:
        out.append('<article class="decision"><div class="cat">Nothing waiting</div><h3>Every open question has a current '
                   'ruling from you.</h3><p class="meanwhile">What remains is material to supply, listed under '
                   '&ldquo;What needs an asset?&rdquo;</p></article>')
    for d in decisions:
        out.append('<article class="decision"><div class="cat">%s</div><h3>%s</h3><p class="meanwhile">Until then: %s</p></article>'
                   % (e(d["category"].capitalize()), e(d["question"]), e(d["meanwhile"])))
    out.append('</div></section>')
    acts = ((state.get("statusModel") or {}).get("questions") or {}).get("WHAT NEEDS MY ACTION?", [])
    out.append('<section class="needs" aria-labelledby="acts"><h2 id="acts">Needs your action</h2><p>Things only you can supply '
               'or do. They are not decisions: nothing here waits for an answer, only for the thing itself.</p><div class="decisions">')
    for a in acts:
        out.append('<article class="decision"><div class="cat">Your action</div><h3>%s</h3><p class="meanwhile">Unblocks: %s</p></article>'
                   % (e(a["item"]), e("; ".join(a["unblocks"]))))
    if not acts:
        out.append('<article class="decision"><div class="cat">Nothing waiting</div><h3>Nothing needs your action.</h3></article>')
    out.append('</div></section>')
    for q, lines in brief["answers"].items():
        if q == "WHAT NEEDS MY DECISION?":
            continue
        out.append('<div class="q"><h2>%s</h2><div><ul>' % e(_sentence(q)))
        for ln in lines:
            cls = " unknown" if ln["state"] == "UNKNOWN" else ""
            out.append('<li><span class="chip%s">%s</span><span>%s</span></li>'
                       % (cls, e(STATE_LABEL.get(ln["state"], ln["state"].capitalize())), e(ln["text"])))
        out.append('</ul>')
        if q == "WHAT WORKS?":
            out.append('<p class="synth">MIND synthesis: %s</p>' % e(brief["mindSynthesis"]["why"]))
        out.append('</div></div>')
    out.append('<section class="block"><h2>Customs</h2><p>Every system passes the same border: identity, what is '
               'claimed, what was observed, discrepancies, what it may export. The verdict is advice to you.</p>'
               '<div class="scroll"><table><thead><tr><th>System</th><th>Verdict</th><th>Why</th><th>May export</th>'
               '</tr></thead><tbody>')
    for sid, r in all_reports(state).items():
        out.append('<tr class="%s"><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            "missing" if r["recommendation"] == "AWAITING_ARTIFACT" else "", e(r["name"]),
            e(r["recommendation"].replace("_", " ").capitalize()), e(r["why"]),
            e(", ".join(r["exportSurface"]["exported"]) or "nothing")))
    out.append('</tbody></table></div></section>')
    out.append('<section class="block"><h2>Systems</h2><p>Identity is commit plus tree plus artifact hash, never a name.</p>'
               '<div class="scroll"><table><thead><tr><th>System</th><th>Current candidate</th><th>Commit / tree</th>'
               '<th>How it is known</th><th>Review</th></tr></thead><tbody>')
    for r in state["truthTable"]:
        s = state["systems"][r["system"]]
        miss = r["currentCandidate"] == "ARTIFACT_MISSING"
        out.append('<tr class="%s"><td><b>%s</b><br><span style="color:var(--muted)">%s</span></td><td>%s</td><td>%s</td>'
                   '<td>%s</td><td>%s</td></tr>' % (
                       "missing" if miss else "", e(s["name"]), e(s["role"]), e(r["currentCandidate"].replace("_", " ").lower() if miss else r["currentCandidate"]),
                       "—" if miss else "<code>%s</code><br><code>%s</code>" % (e(r["commit"][:12]), e(r["tree"][:12])),
                       e(r["verificationState"].replace("_", " ").lower()), e(r["reviewState"])))
    out.append('</tbody></table></div></section>')
    out.append('<section class="block"><h2>Incidents</h2><p>Each one names the evidence and the check that will catch it again.</p>')
    for i in state["incidents"]:
        out.append('<div class="inc %s"><b>%s</b> %s <span style="color:var(--muted)">(%s, %s)</span></div>'
                   % (e(i["severity"]), e(i["id"]), e(i["summary"]), e(i["kind"].replace("_", " ").lower()), e(i["severity"].lower())))
    out.append('</section><section class="block"><h2>Ask the portfolio</h2><p>Standard questions, answered from machine '
               'state. Questions outside this set are refused rather than guessed.</p>')
    for q in QUESTIONS:
        out.append('<div class="q"><h2>%s</h2><div><p style="margin:0">%s</p></div></div>' % (e(q), e(_answer_text(ask(state, q)))))
    camp = run_all(state)["summary"]
    out.append('<p class="synth" style="margin-top:22px">Attack campaign: %s hostile attacks refused (all %s directive '
               'items covered). Disconnecting each system in turn: %s held. Sovereignty: Captain Mind cannot yet be '
               'restored without MIND\'s bundle.</p>' % (e(camp["hostileRefused"]), e(camp["directiveHostileItemsCovered"].split("/")[1]),
                                                          e(camp["degradeHeld"])))
    out.append('</section><section class="block"><h2>Lab</h2><p>Experiments across systems. Maturity runs from idea (X0) '
               'to foundation (X7).</p>')
    for x in state["lab"]["experiments"]:
        tc = x["truthCard"]
        out.append('<details><summary>%s: %s</summary><dl>' % (e(x["maturity"].replace("_", " ")), e(x["title"])))
        for k, label in (("works", "What works"), ("simulated", "What is simulated"), ("missing", "What is missing"),
                         ("tested", "What was tested"), ("failed", "What failed"), ("mayEnable", "What it may enable"),
                         ("mustNotClaim", "Must not be claimed")):
            out.append('<dt>%s</dt><dd>%s</dd>' % (label, e(tc[k])))
        out.append('</dl></details>')
    out.append('</section><section class="block"><h2>Contract map</h2><p>Who may ask whom for what, by contract. A dashed '
               'line is permission on paper; nothing is wired.</p><pre class="mermaid">%s</pre></section>' % e(state["mermaid"]))
    out.append('<footer>Generated by scripts/build_state.py from the committed evidence in the Track-1 repository. '
               'Builder-tested only. Not independently reviewed.</footer></div>')
    out.append('<script type="application/json" id="search-index">%s</script>'
               % json.dumps(search_index(state), sort_keys=True, ensure_ascii=False).replace("</", "<\\/"))
    out.append('<script>%s</script></body></html>' % SEARCH_JS)
    return "\n".join(out)
