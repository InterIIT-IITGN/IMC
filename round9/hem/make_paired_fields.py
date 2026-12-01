"""Prepare identical 23-dealer fields with one seat changed for paired R9 tests."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
source = ROOT / 'round9/fields/bt9_c.json'
field = json.loads(source.read_text(encoding='utf-8'))
indices = [i for i, bot in enumerate(field) if bot['name'] == 'raj_v3']
assert len(field) == 23 and len(indices) == 1
seat = indices[0]
variants = {
    'raj': ('round9/final_submission/3089_round9.py', {}),
    'off': ('round9/hem/hem_r9_v1.py', {'group_relief_bps': 0}),
    'v2': ('round9/hem/hem_r9_v2.py', {}),
    'v3': ('round9/hem/hem_r9_v3.py', {}),
    'on': ('round9/hem/hem_r9_v1.py', {}),
}
for suffix, (path, params) in variants.items():
    assert (ROOT / path).is_file()
    copy = [dict(bot) for bot in field]
    copy[seat] = {'name': 'hem_test', 'file': path, 'params': params}
    assert len({bot['name'] for bot in copy}) == 23
    out = ROOT / f'round9/hem/field_paired_{suffix}.json'
    out.write_text(json.dumps(copy, indent=2) + '\n', encoding='utf-8')
    print(out)
