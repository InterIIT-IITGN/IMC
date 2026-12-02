"""Prove the candidate reduces to the submitted Raj strategy when relief is disabled."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'round9/final_submission/3089_round9.py'
HEM = ROOT / 'round9/hem/hem_r9_v1.py'
EXTRA = {'group_relief_bps', 'group_relief_start', 'group_relief_cost_cap', 'group_relief_alpha_floor'}

class EquivalenceTest(unittest.TestCase):
    def test_disabled_candidate_contains_the_exact_baseline(self):
        base = ast.parse(BASE.read_text(encoding='utf-8'))
        candidate = ast.parse(HEM.read_text(encoding='utf-8'))
        cls = next(n for n in candidate.body if isinstance(n, ast.ClassDef) and n.name == 'Dealer')
        cls.body = [n for n in cls.body if not (isinstance(n, ast.FunctionDef) and n.name == '_group_relief_value')]
        init = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
        self.assertEqual([a.arg for a in init.args.args[-4:]], list(('group_relief_bps', 'group_relief_start', 'group_relief_cost_cap', 'group_relief_alpha_floor')))
        init.args.args = init.args.args[:-4]
        init.args.defaults = init.args.defaults[:-4]
        init.body = [n for n in init.body if not (isinstance(n, ast.Assign) and len(n.targets) == 1
                     and isinstance(n.targets[0], ast.Attribute) and n.targets[0].attr in EXTRA)]
        quote = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_quote')
        feature = [n for n in quote.body if isinstance(n, ast.If) and 'group_relief_bps' in ast.unparse(n.test)]
        self.assertEqual(len(feature), 1)
        self.assertFalse(feature[0].orelse)
        quote.body.remove(feature[0])
        self.assertEqual(ast.dump(candidate, include_attributes=False), ast.dump(base, include_attributes=False))

if __name__ == '__main__':
    unittest.main()
