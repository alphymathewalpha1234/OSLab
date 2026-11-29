# Screenshots to capture (11)

Run these on your own machine and save each screenshot in this folder with the suggested name.
Open a terminal in the `OSLab` folder first.

| # | File name | What to run | What must be visible |
|---|---|---|---|
| 1 | 01_menu.png | `python3 main.py` | the main menu |
| 2 | 02_scheduling.png | menu 1 -> 1 | Gantt charts and the comparison table |
| 3 | 03_paging.png | menu 2 -> 1 | LRU trace and the FIFO/LRU/OPT comparison (15 / 12 / 9) |
| 4 | 04_partitions.png | menu 2 -> 3 | first/best/worst-fit results |
| 5 | 05_banker.png | menu 3 -> 1 | safe sequence, granted request, denied unsafe request, detected deadlock |
| 6 | 06_disk.png | menu 4 -> 1 | the six algorithms and total head movement |
| 7 | 07_files.png | menu 4 -> 3 | contiguous / linked / indexed allocation and the bitmap |
| 8 | 08_errors.png | menu 1 -> 2, then type `abc` and a burst of `0` | the "Invalid input ... try again" messages |
| 9 | 09_bash_sysinfo.png | menu 6 | live CPU / memory / disk figures |
| 10 | 10_log_summary.png | menu 7 | INFO / WARNING / ERROR counts |
| 11 | 11_tests.png | `python3 -m unittest discover -s tests -v` | the "Ran 99 tests ... OK" line |

Tip for the viva: run `python3 main.py --auto` once, then `bash scripts/run_all.sh`, and have
`outputs/charts/` open to show the graphs.
