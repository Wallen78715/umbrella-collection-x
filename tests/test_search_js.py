"""The cockpit's search JavaScript, run under node against a stubbed page (FR-T1-035). Skipped where node is absent:
restoring Track 1 needs only Python; these tests add evidence where node exists."""
import json
import shutil
import subprocess
import unittest

from empire.cockpit import SEARCH_JS

NODE = shutil.which("node")
HARNESS = r"""
const idx = %s, queries = %s, els = {};
function el(id){ return els[id] || (els[id] = {id, textContent: id === 'search-index' ? JSON.stringify(idx) : '',
  innerHTML: '', value: '', handlers: {}, addEventListener(t, f){ this.handlers[t] = f; }}); }
global.document = { getElementById: el };
%s
const results = queries.map(v => { el('q').value = v; el('q').handlers.input();
  return [el('count').textContent, el('results').innerHTML]; });
console.log(JSON.stringify(results));
"""


def entry(i, **kw):
    e = {"t": "System", "id": "ID%d" % i, "title": "title %d" % i, "state": "OBSERVED", "text": ""}
    e.update(kw)
    return e


@unittest.skipUnless(NODE, "node is not installed here")
class SearchJsTests(unittest.TestCase):
    def search(self, index, *queries):
        prog = HARNESS % (json.dumps(index), json.dumps(list(queries)), SEARCH_JS)
        p = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        return json.loads(p.stdout)

    def test_empty_and_whitespace_queries_show_nothing(self):
        for count, html in self.search([entry(1)], "", "   ", "\t"):
            self.assertEqual((count, html), ("", ""))

    def test_case_insensitive_and_every_field_is_searched(self):
        idx = [entry(1, t="Capability"), entry(2, id="LION_BEAT"), entry(3, title="Captain Voice"),
               entry(4, state="CANON_REQUIRED"), entry(5, text="lighthouse")]
        got = self.search(idx, "capability", "lion_beat", "CAPTAIN", "canon_required", "LightHouse")
        for (count, html), want in zip(got, ("ID1", "LION_BEAT", "ID3", "ID4", "ID5")):
            self.assertEqual(count, "1 match")
            self.assertIn("<b>%s</b>" % want, html)

    def test_every_term_must_match(self):
        idx = [entry(1, title="alpha beta"), entry(2, title="alpha"), entry(3, title="beta")]
        count, html = self.search(idx, "alpha beta")[0]
        self.assertEqual(count, "1 match")
        self.assertIn("<b>ID1</b>", html)

    def test_counts_plural_and_none(self):
        idx = [entry(1, title="qqq www"), entry(2, title="qqq")]
        (c2, _), (c1, _), (c0, h0) = self.search(idx, "qqq", "www", "zzz")
        self.assertEqual((c2, c1), ("2 matches", "1 match"))
        self.assertEqual((c0, h0), ("No matches. Unknown stays unknown: nothing here was guessed.", ""))

    def test_results_cap_at_fifty_and_say_so(self):
        (c60, h60), = self.search([entry(i, title="hit") for i in range(60)], "hit")
        self.assertEqual((c60, h60.count("<li>")), ("60 matches, first 50 shown", 50))
        (c50, h50), = self.search([entry(i, title="hit") for i in range(50)], "hit")
        self.assertEqual((c50, h50.count("<li>")), ("50 matches", 50))
        (c51, h51), = self.search([entry(i, title="hit") for i in range(51)], "hit")       # the exact boundary
        self.assertEqual((c51, h51.count("<li>")), ("51 matches, first 50 shown", 50))

    def test_everything_shown_is_escaped(self):
        evil = '<img src=x onerror="alert(1)">&\''
        idx = [entry(1, t=evil + "T", id=evil + "I", title=evil + "X", state=evil + "S", text="find me")]
        count, html = self.search(idx, "find")[0]
        self.assertEqual(count, "1 match")
        self.assertNotIn("<img", html)
        self.assertEqual(html.count("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;&amp;&#39;"), 4)


if __name__ == "__main__":
    unittest.main()
