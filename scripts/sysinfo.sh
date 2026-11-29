#!/usr/bin/env bash
# Live host statistics read from /proc and df.
set -euo pipefail

echo "Host         : $(hostname)"
echo "Kernel       : $(uname -sr)"
echo "CPU cores    : $(grep -c '^processor' /proc/cpuinfo)"
echo "Load average : $(cut -d' ' -f1-3 /proc/loadavg)"
awk '/MemTotal/ {t=$2} /MemAvailable/ {a=$2}
     END {printf "Memory (MB)  : total=%d used=%d free=%d (%.1f%% used)\n",
          t/1024, (t-a)/1024, a/1024, (t-a)*100/t}' /proc/meminfo
df -h / | awk 'NR==2 {printf "Disk (/)     : size=%s used=%s avail=%s (%s used)\n", $2, $3, $4, $5}'
echo "Uptime (s)   : $(cut -d' ' -f1 /proc/uptime)"
