#!/usr/bin/env bash
set -euo pipefail
# Safe apply script for kline paging changes
# - Backs up current files if they exist
# - Overwrites files with the new versions
# Run from repo root (project root). Adjust paths if needed.

ROOT_DIR="$(pwd)"

echo "Applying kline paging patch from $ROOT_DIR"

backup() {
  f="$1"
  if [ -f "$f" ]; then
    cp -v "$f" "$f.bak"
  fi
}

write_file() {
  path="$1"
  cat > "$path" <<'PY'
$2
PY
}

# tigertrade/tiger1.py
backup "tigertrade/tiger1.py"
cat > tigertrade/tiger1.py <<'PY'
$(sed -n '1,400p' /home/cx/tigertrade/tiger1.py)
PY

# tests/test_kline_data.py
backup "tests/test_kline_data.py"
cat > tests/test_kline_data.py <<'PY'
$(sed -n '1,400p' /home/cx/tests/test_kline_data.py)
PY

# Make script executable
chmod +x /home/cx/kline-paging-apply.sh

echo "Patch applied. Originals saved as *.bak where present."

echo "Run tests with: PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest tests/test_kline_data.py -q"
