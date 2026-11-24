#!/usr/bin/env bash
# Set up a Linux machine for the Round 8 backtester (run from the repository root, over SSH).
#
#   bash round8/backtest/remote/setup_linux.sh docker   # build the Docker image (preferred: same image as the live job)
#   bash round8/backtest/remote/setup_linux.sh native   # no Docker: Python 3.12.13 + numpy 2.3.5 + websockets 16.0 in .venv-bt
set -euo pipefail
mode="${1:-docker}"
cd "$(dirname "$0")/../../.."
echo "cores: $(nproc --all)   memory: $(free -g | awk '/Mem:/{print $2}') GB   max parallel sessions (6 CPUs each): $(( $(nproc --all) / 6 ))"
if [ "$mode" = docker ]; then
    command -v docker >/dev/null || { echo "docker not found; use: $0 native"; exit 1; }
    python3 round8/backtest/backtest.py build
else
    if ! command -v uv >/dev/null; then
        curl -LsSf https://astral.sh/uv/install.sh | sh
        export PATH="$HOME/.local/bin:$PATH"
    fi
    uv python install 3.12.13
    uv venv --python 3.12.13 .venv-bt
    uv pip install --python .venv-bt/bin/python numpy==2.3.5 websockets==16.0 pandas pytest
    .venv-bt/bin/python -c "import sys, numpy, websockets; print(sys.version.split()[0], numpy.__version__, websockets.__version__)"
    command -v systemd-run >/dev/null && systemd-run --user --scope --quiet -p CPUQuota=600% true \
        && echo "systemd-run --user scopes work: sessions get the 6-CPU quota" \
        || echo "WARNING: systemd-run --user scopes unavailable: sessions would run without the CPU quota (use Docker)"
fi
.venv-bt/bin/python -m pytest round8/backtest -q 2>/dev/null || python3 -m pytest round8/backtest -q || true
