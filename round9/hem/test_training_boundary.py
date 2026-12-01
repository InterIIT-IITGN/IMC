"""Check that training-only history parsing does not consume later rows."""
import tempfile
import unittest
from pathlib import Path
from round8.backtest.gen_session import read_history

class TrainingBoundaryTest(unittest.TestCase):
    def test_limit_does_not_read_reserved_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'data.csv'
            p.write_text('time,round,version,T001\n0,1,1,10\n1,1,2,11\ninvalid,reserved,row,not-a-number\n')
            products, rows = read_history(p, max_rows=2)
            self.assertEqual(products, ['T001'])
            self.assertEqual(rows[:, 0].tolist(), [10.0, 11.0])
            with self.assertRaises(ValueError):
                read_history(p)

if __name__ == '__main__':
    unittest.main()
