#!/usr/bin/env bash
# Reproduce the whole project: tests, full automatic run, Bash helpers.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== 1. Unit and integration tests ==="
python3 -m unittest discover -s tests -v 2>&1 | tee outputs/traces/test_results.txt | tail -n 6

echo
echo "=== 2. Automatic run of every module + analysis ==="
python3 main.py --auto

echo
echo "=== 3. Error-handling demo (invalid input, re-prompts, bad dataset) ==="
{
  printf '9\n1\n2\nabc\n1\n0 0\n0 5\n0\n2\n0\n' | python3 main.py
  echo "--- bad dataset run ---"
  python3 main.py --auto --data data/does_not_exist.json || echo "exit code: $?"
} 2>&1 | tee outputs/traces/error_handling_demo.txt | tail -n 14

echo
echo "=== 4. Bash helpers ==="
bash scripts/sysinfo.sh | tee outputs/traces/sysinfo.txt
echo
bash scripts/log_summary.sh | tee outputs/traces/log_summary.txt

echo
echo "Done. See outputs/ for traces, tables and charts."
