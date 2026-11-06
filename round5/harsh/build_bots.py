"""Inline round5/harsh/constants.py into the bot templates -> round5/harsh/<name>.py (submission-ready single files)."""
from pathlib import Path
H = Path(__file__).resolve().parent
const = (H / 'constants.py').read_text()
for name in ('harsh_r5_v2', 'strategy_r5_v2'):
    t = H / f'{name}.template.py'
    if t.exists():
        (H / f'{name}.py').write_text(t.read_text().replace('#@@CONSTANTS@@', const))
        print('built', name)
