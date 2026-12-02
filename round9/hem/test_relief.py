"""Focused arithmetic and risk-invariant checks; these do not rank bots."""
import importlib.util
import unittest
from pathlib import Path
import numpy as np

PATH = Path(__file__).with_name('hem_r9_v1.py')
spec = importlib.util.spec_from_file_location('hem_r9_relief_check', PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class ReliefChecks(unittest.TestCase):
    def setUp(self):
        self.bot = mod.Dealer()
        self.bot.ng = 1
        self.bot.g_of = [[(0, 1.0)]]
        self.bot.g_ilim = np.array([100.0])
        self.bot.g_slim = np.array([50.0])
        self.bot._gsum = lambda up, dn: (np.array([up[0]]), np.array([dn[0]]))

    def reward(self, pos, delta, alpha=0, notional=1000, closing=False):
        return self.bot._group_relief_value(np.array([0]), np.array([delta]), np.array([alpha]),
                                            np.array([notional]), np.array([pos]), closing)[0]

    def test_only_real_relief_near_limit(self):
        self.assertEqual(self.reward(30, -5), 0)
        self.assertEqual(self.reward(95, 5), 0)
        self.assertGreater(self.reward(95, -5), 0)
        self.assertEqual(self.reward(-95, -5), 0)
        self.assertGreater(self.reward(-95, 5), 0)

    def test_no_reward_for_crossing_to_larger_exposure(self):
        self.assertEqual(self.reward(95, -200), 0)

    def test_bad_signal_blocks_extra_relief(self):
        self.assertEqual(self.reward(95, -5, alpha=-6), 0)
        self.assertLess(self.reward(95, -5, alpha=-2.5), self.reward(95, -5, alpha=0))

    def test_currency_cap_and_closing_limit(self):
        self.assertLessEqual(self.reward(95, -5, notional=1_000_000), .01)
        self.assertEqual(self.reward(40, -5), 0)
        self.assertGreater(self.reward(40, -5, closing=True), 0)

    def test_negative_group_weights(self):
        self.bot.g_of = [[(0, -1.0)]]
        self.bot._gsum = lambda up, dn: (np.array([-up[0]]), np.array([-dn[0]]))
        self.assertGreater(self.reward(95, -5), 0)
        self.assertEqual(self.reward(95, 5), 0)

    def test_overlapping_groups_do_not_double_reward(self):
        one = self.reward(95, -5)
        self.bot.ng = 2
        self.bot.g_of = [[(0, 1.0), (1, 1.0)]]
        self.bot.g_ilim = np.array([100.0, 100.0])
        self.bot.g_slim = np.array([50.0, 50.0])
        self.bot._gsum = lambda up, dn: (np.array([up[0], up[0]]), np.array([dn[0], dn[0]]))
        self.assertAlmostEqual(self.reward(95, -5), one)

    def test_switch_off(self):
        self.bot.group_relief_bps = 0
        self.assertEqual(self.reward(95, -5), 0)

if __name__ == '__main__':
    unittest.main()
