"""Records every callback of kalp_final (inputs, wall time at entry, output) to /out/rec_kalp.pkl. Backtest field only."""
import importlib.util
import os
import pickle
import time

_spec = importlib.util.spec_from_file_location("kf_src", os.environ.get("REC_SRC", "/work/round9/strategies/kalp_final_r9.py"))
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)
_PATH = os.environ.get("REC_OUT", "/out/rec_kalp.pkl")


class Dealer(_m.Dealer):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._buf, self._fh = [], open(_PATH, "ab")
        pickle.dump(("init", kw, time.time(), None), self._fh)

    def _rec(self, name, args, t, out):
        self._buf.append((name, pickle.dumps(args, protocol=5), t, pickle.dumps(out, protocol=5)))
        if len(self._buf) >= 200:
            for r in self._buf:
                pickle.dump(r, self._fh)
            self._fh.flush()
            self._buf = []

    def on_market(self, market, portfolio, exchange=None):
        t = time.time(); out = super().on_market(market, portfolio, exchange); self._rec("on_market", (market, portfolio), t, out); return out

    def hedge(self, market, portfolio):
        t = time.time(); out = super().hedge(market, portfolio); self._rec("hedge", (market, portfolio), t, out); return out

    def quote(self, orders, market, portfolio):
        t = time.time(); out = super().quote(orders, market, portfolio); self._rec("quote", (orders, market, portfolio), t, out); return out

    def on_customer_result(self, result):
        t = time.time(); out = super().on_customer_result(result); self._rec("on_customer_result", (result,), t, out); return out

    def on_ack(self, ack):
        t = time.time(); out = super().on_ack(ack); self._rec("on_ack", (ack,), t, out); return out
