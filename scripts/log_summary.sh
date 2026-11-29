#!/usr/bin/env bash
# Summarise logs/activity.log using grep and awk.
# Usage: log_summary.sh [path-to-log]
set -euo pipefail

LOG="${1:-$(dirname "$0")/../logs/activity.log}"
if [ ! -f "$LOG" ]; then
    echo "log file not found: $LOG" >&2
    exit 1
fi

echo "Log file : $LOG"
echo "Entries  : $(wc -l < "$LOG")"
echo "INFO     : $(grep -c ' | INFO | ' "$LOG" || true)"
echo "WARNING  : $(grep -c ' | WARNING | ' "$LOG" || true)"
echo "ERROR    : $(grep -c ' | ERROR | ' "$LOG" || true)"
echo "Most frequent actions:"
awk -F' \\| ' '{split($3, w, " "); count[w[1]]++}
     END {for (k in count) printf "  %-12s %d\n", k, count[k]}' "$LOG" | sort -k2 -nr | head -5
echo "Last error:"
grep ' | ERROR | ' "$LOG" | tail -1 || echo "  (none)"
