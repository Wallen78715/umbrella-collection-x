"""Lion Beat passport probe against STUB products (node). Skipped where node is absent."""
import os
import shutil
import tempfile
import unittest

from empire.lionbeat_live import probe
from tests.helpers import make_repo, make_bundle

NODE = shutil.which("node")
PRODUCT = r"""
const CAP_STATES = ['OFF', 'READY', 'BLOCKED', 'UNAVAILABLE'%(extra_state)s];
const BLOCKED_FOREVER_IN_V1 = ['cap_camera', 'cap_biometrics'];
function createProduct() {
  const caps = { lb_dance_session: 'READY', cap_camera: '%(camera)s', cap_biometrics: 'BLOCKED', cap_captain_runtime_asset: '%(captain_cap)s' };
  return {
    boot: () => ({ product: '%(product)s', booted: true, peer: '%(peer)s', restored: false }),
    describe: () => ({ product: 'LION_BEAT', mode: '%(mode)s', peer: { peer: 'LION_LAND', status: '%(peer)s' },
                       families: %(families)d, subjects: 0, capabilities: caps }),
    capability: (c) => caps[c],
    captain: { describe: () => ({ asset_state: '%(asset)s', substitute_used: %(substitute)s }) },
  };
}
%(crash)s
module.exports = { createProduct, CAP_STATES, BLOCKED_FOREVER_IN_V1 };
"""
HONEST = dict(extra_state="", camera="BLOCKED", captain_cap="UNAVAILABLE", product="LION_BEAT", peer="UNAVAILABLE",
              mode="SOLO", families=0, asset="AWAITING_APPROVED_CAPTAIN_COMMANDER_PRODUCTION_ASSET",
              substitute="false", crash="")


@unittest.skipUnless(NODE, "node is not installed here")
class LionBeatProbeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_stub(self, name, **kw):
        v = dict(HONEST, **kw)
        ids = make_repo(os.path.join(self.d, name), {"src/product.js": PRODUCT % v}, tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return probe(b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)

    def test_honest_product_is_verified(self):
        r = self.run_stub("ok")
        self.assertEqual(r["state"], "VERIFIED", r.get("why"))
        self.assertTrue(all(r["laws"].values()))

    def test_each_law_can_fail(self):
        for name, kw, law in (("id", {"product": "SOMETHING_ELSE"}, "identity"),
                              ("peer", {"peer": "READY"}, "soloWhenPeerAbsent"),
                              ("cam", {"camera": "READY"}, "sensingBlocked"),
                              ("capt", {"asset": "APPROVED", "substitute": "true"}, "captainNotFaked"),
                              ("vocab", {"captain_cap": "AWAITING_ASSET"}, "statesInVocabulary"),
                              ("data", {"families": 2}, "freshHasNoPersonalData")):
            r = self.run_stub(name, **kw)
            self.assertEqual(r["state"], "CONTRACT_VIOLATION", name)
            self.assertIn(law, r["why"], name)
            self.assertEqual(sum(not v for v in r["laws"].values()), 1, name)       # exactly the law that was broken

    def test_a_declared_extra_state_is_in_vocabulary(self):
        self.assertEqual(self.run_stub("decl", captain_cap="AWAITING_ASSET", extra_state=", 'AWAITING_ASSET'")["state"],
                         "VERIFIED")                                                 # the fix Lion Beat's builder could make

    def test_a_crashing_product_is_an_error(self):
        self.assertEqual(self.run_stub("crash", crash="throw new Error('boom');")["state"], "ERROR")


if __name__ == "__main__":
    unittest.main()
