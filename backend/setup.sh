#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

find_python() {
  for cmd in python3.12 python3.11 python3.10 python3; do
    if command -v "$cmd" >/dev/null 2>&1; then
      if "$cmd" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
        echo "$cmd"
        return 0
      fi
    fi
  done
  return 1
}

PYTHON=$(find_python) || {
  echo "错误: 未找到 Python 3.10+（FastAPI 要求）。" >&2
  echo "macOS 可安装: brew install python@3.12" >&2
  exit 1
}

echo "使用 $PYTHON ($($PYTHON --version))"
"$PYTHON" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -r requirements.txt

echo
echo "依赖安装完成。启动后端:"
echo "  source .venv/bin/activate"
echo "  uvicorn app.main:app --host 0.0.0.0 --port 8007 --reload"
