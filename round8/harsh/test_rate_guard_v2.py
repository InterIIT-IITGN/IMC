"""Unit test of harsh_r8_v2's message-rate guard (live exchange disconnects a dealer above 500 messages / second)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("hv2", str(ROOT / "round8/strategies/harsh_r8_v2.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = [100.0]
m.time.monotonic = lambda: T[0]          # module-level `time` is the real module: patch a fake clock on it
d = m.Dealer()
for _ in range(299):
    d._sent()
LM = {"closes_at": 1.0}
assert d._rate(LM) == 299 and d._rate() == 0
orders = [{"order_id": "1", "customer_id": "X", "product_id": "M001", "side": "BUY", "quantity": 2}]
d._sent()
assert d._rate(LM) == 300
assert d.quote(orders, {"interval_id": 1, "prices": {}, "closes_at": 1.0}, {"positions": {}}) == {} and d.n_rate_skips == 1
T[0] += 0.999
assert d._rate(LM) == 300
T[0] += 0.002
assert d._rate(LM) == 0
print("rate guard ok")
