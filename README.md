# OSLab - Integrated OS Resource-Management Simulator

One Python application that simulates four operating-system resource-management areas from a single
menu and a single JSON dataset, with Bash scripts for live host statistics and log summaries.
All modules share one validation layer, one result format, one logger and one reporting layer.

| Module | Algorithms | Syllabus unit |
|---|---|---|
| `scheduler` | FCFS, SJF, SRTF, Round Robin, Priority | 1 |
| `memory` | FIFO / LRU / OPT page replacement; first / best / worst-fit partition allocation | 2, 3 |
| `deadlock` | Banker's safety algorithm, resource-request algorithm, deadlock detection | 2 |
| `storage` | Disk scheduling (FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK); file allocation (contiguous, linked, indexed); bitmap and free-list free-space views | 3, 4 |

## Requirements
- Python 3.8+ and `matplotlib` (`pip install matplotlib`) for the charts
- Bash (Linux, macOS, or WSL / Git Bash on Windows) for the helper scripts

## How to run
```bash
cd OSLab
python3 main.py                  # interactive menu (uses data/sample_input.json)
python3 main.py --data my.json   # use another dataset
python3 main.py --auto           # run every module non-interactively, write traces/tables/charts
bash scripts/run_all.sh          # tests + full run + error demo + Bash helpers (reproduces everything)
python3 -m unittest discover -s tests -v    # 99 automated tests
```
Exit codes: `0` success, `2` bad or missing dataset.

## Menu
```
1) CPU scheduling            dataset or manual entry; Gantt chart + metrics for all 5 algorithms
2) Memory management         page-replacement traces; partition allocation
3) Deadlock (Banker's)       safety check, resource requests, deadlock detection
4) Storage                   disk scheduling; file allocation + free-space bitmap
5) Run full analysis         tables (CSV) and charts in outputs/
6) System info (Bash)        live CPU / memory / disk from /proc and df
7) Activity-log summary      grep/awk summary of logs/activity.log
0) Exit
```
Every input prompt re-prompts on bad values; a last-resort exception guard keeps the menu alive;
every action, warning and error is written to `logs/activity.log`.

## Project layout
```
main.py                 menu application and --auto mode
oslab/validators.py     all input rules
oslab/scheduler.py      CPU scheduling            oslab/memory.py    paging + partitions
oslab/deadlock.py       Banker's + detection      oslab/storage.py   disk + file allocation
oslab/reporting.py      tables, Gantt, CSV, charts, logger
oslab/analysis.py       datasets and comparisons  oslab/bash_bridge.py  Python -> Bash (subprocess, timeout, BashError)
scripts/                sysinfo.sh, log_summary.sh, run_all.sh
data/sample_input.json  sample dataset (all four modules)
tests/test_oslab.py     99 tests
outputs/                traces/  tables/  charts/  screenshots/
logs/activity.log       activity log
```

## Dataset format (`data/sample_input.json`)
`processes` (pid, arrival, burst, priority), `quantum`, `memory` (frames, reference_string, partitions,
process_sizes), `deadlock` (available, max, allocation, requests, detection), `storage` (head, cylinders,
direction, queue, files: total_blocks, used, list).

## Results summary (full tables in `outputs/traces/analysis_tables.txt`, charts in `outputs/charts/`)
Datasets: A mixed arrivals, B convoy (one 24-unit job first), C all arrive at t=0, D mean of 30 seeded
random workloads. Round Robin quantum = 4.

| Avg waiting time | FCFS | SJF | SRTF | RR(q=4) | Priority |
|---|---|---|---|---|---|
| A: mixed | 9.8 | 7.0 | 6.0 | 11.8 | 9.0 |
| B: convoy | 20.6 | 19.2 | 3.4 | 6.6 | 20.4 |
| C: all at t=0 | 9.6 | 3.2 | 3.2 | 7.4 | 8.2 |
| D: 30 random (mean) | 18.41 | 13.73 | 12.88 | 24.9 | 19.86 |

Technical observations
1. **Convoy effect:** in B, FCFS waits 20.6 vs 3.4 for SRTF. Non-preemptive SJF (19.2) cannot help once the long job is running.
2. **SRTF** has the lowest average waiting time on all four datasets (tied with SJF on C) but costs more context switches (8.33 vs 7.0 on D) and can starve long jobs.
3. **Round Robin** trades waiting time for responsiveness: worst waiting on D (24.9) but best response time (8.09 vs 11.6 for SRTF), with about twice the context switches (17.2 vs 8.33).
4. **OPT is a lower bound:** OPT <= FIFO and LRU at every frame count on all three strings (tested). On the cyclic-loop string LRU gives no gain over FIFO (17 vs 17 faults at 3 frames) while OPT needs only 10.
5. **Belady's anomaly reproduced:** FIFO on `1,2,3,4,1,2,5,1,2,3,4,5` faults 9 times with 3 frames but 10 with 4; LRU and OPT never get worse with more frames.
6. **Disk:** on the textbook queue (head 53, 200 cylinders) FCFS/SSTF/SCAN/C-SCAN/LOOK/C-LOOK = 640/236/331/382/299/322. SSTF is lowest on two of three queues, but on the random queue LOOK beats it (223 vs 270): SSTF is greedy, not optimal, and can starve far requests. LOOK/C-LOOK beat SCAN/C-SCAN because they turn at the last request instead of the disk edge. FCFS is worst on the random queue (1355).
7. **Partitions:** best-fit placed all four processes (internal fragmentation 433, utilization 68.6%); first-fit and worst-fit each left one unplaced (43.6%).
8. **File allocation:** with 24 blocks and 6 already used, contiguous allocation failed one file (9 free blocks, but the largest free run is 5: external fragmentation). Linked and indexed placed all three; indexed spends one extra index block per file.

## Testing and reliability
99 automated tests (`tests/test_oslab.py`, results in `outputs/traces/test_results.txt`):

| Category | Examples |
|---|---|
| Valid | classic FCFS/SJF/RR averages 17 / 3 / 5.67; paging 15/12/9; Banker's sequence P1,P3,P4,P0,P2; disk 640/236/331/382/299/322 |
| Invalid | empty list, burst 0, negative arrival, duplicate PID, quantum 0, frames 0 or 65, out-of-range cylinder, mismatched matrices, corrupt JSON, missing file |
| Boundary | single process, idle gap at start/middle, quantum 1 and quantum > all bursts, one frame, frames >= distinct pages, head at 0 and at last cylinder, duplicate requests, zero resource request |
| Integration | `--auto` exit 0, bad dataset exit 2, EOF on stdin, bad manual entry then recovery, Bash helpers |

## Assumptions and limitations
Integer time units; zero context-switch cost; lower priority number = higher priority; fixed memory
partitions (one process each); C-SCAN / C-LOOK count the return jump; SCAN/C-SCAN go to the disk edge;
file allocation places files in the order given; results are simulations, not measurements of a live kernel.
Possible extensions: multilevel feedback queue, LFU / Clock replacement, segmentation, synchronization problems.
