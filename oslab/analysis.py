"""Phase 3: run common datasets, compare algorithms, write tables and charts."""
import random

from . import deadlock, memory, scheduler, storage
from .reporting import bar_chart, line_chart, out_dir, table, write_csv, write_text

QUANTUM = 4

DATASETS = {
    "A: mixed": [
        {"pid": "P1", "arrival": 0, "burst": 8, "priority": 3},
        {"pid": "P2", "arrival": 1, "burst": 4, "priority": 1},
        {"pid": "P3", "arrival": 2, "burst": 9, "priority": 4},
        {"pid": "P4", "arrival": 3, "burst": 5, "priority": 2},
        {"pid": "P5", "arrival": 12, "burst": 2, "priority": 5},
    ],
    # one long job first, short jobs arrive just after -> convoy effect
    "B: convoy": [
        {"pid": "P1", "arrival": 0, "burst": 24, "priority": 3},
        {"pid": "P2", "arrival": 1, "burst": 3, "priority": 2},
        {"pid": "P3", "arrival": 2, "burst": 2, "priority": 1},
        {"pid": "P4", "arrival": 3, "burst": 4, "priority": 4},
        {"pid": "P5", "arrival": 4, "burst": 1, "priority": 5},
    ],
    "C: all at t=0": [
        {"pid": "P1", "arrival": 0, "burst": 10, "priority": 3},
        {"pid": "P2", "arrival": 0, "burst": 1, "priority": 1},
        {"pid": "P3", "arrival": 0, "burst": 2, "priority": 4},
        {"pid": "P4", "arrival": 0, "burst": 1, "priority": 5},
        {"pid": "P5", "arrival": 0, "burst": 5, "priority": 2},
    ],
}


def random_workload(seed, n=8):
    rng = random.Random(seed)
    return [{"pid": f"P{i + 1}", "arrival": rng.randint(0, 20),
             "burst": rng.randint(1, 15), "priority": rng.randint(1, 6)}
            for i in range(n)]


def cpu_comparison(n_random=30):
    """{dataset: {algorithm: {avg_waiting, avg_turnaround, avg_response, context_switches}}}"""
    table_ = {}
    for name, procs in DATASETS.items():
        table_[name] = {r["algorithm"]: r for r in scheduler.run_all(procs, QUANTUM)}
    runs = [scheduler.run_all(random_workload(s), QUANTUM) for s in range(n_random)]
    mean = {}
    for k in range(len(runs[0])):
        algo = runs[0][k]["algorithm"]
        mean[algo] = {m: round(sum(r[k][m] for r in runs) / n_random, 2)
                      for m in ("avg_waiting", "avg_turnaround",
                                "avg_response", "context_switches")}
    table_[f"D: {n_random} random (mean)"] = mean
    return table_


PAGING_STRINGS = {
    "Textbook (20 refs)": [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1],
    "Cyclic loop": [1, 2, 3, 1, 2, 3, 4, 1, 2, 3, 4, 5, 1, 2, 3, 4, 5, 1, 2, 3],
    "Belady": [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5],
}

def random_queue(seed, n=20, cylinders=200):
    rng = random.Random(seed)          # one generator, so the requests differ
    return [rng.randint(0, cylinders - 1) for _ in range(n)]


DISK_QUEUES = {
    "Textbook queue": ([98, 183, 37, 122, 14, 124, 65, 67], 53),
    "Random 20 req (seed 7)": (random_queue(7), 100),
    "Clustered near head": ([60, 55, 70, 52, 65, 58, 75, 50, 180, 45], 56),
}


def run_all(verbose=True):
    """Generate every table and chart. Returns a dict of the key numbers."""
    tables, charts = out_dir("tables"), out_dir("charts")
    summary, text = {}, []

    # ---------- CPU ----------
    cpu = cpu_comparison()
    summary["cpu"] = cpu
    algos = list(next(iter(cpu.values())).keys())
    groups = list(cpu.keys())
    for metric, label, fname in (("avg_waiting", "Average waiting time", "cpu_avg_waiting.png"),
                                 ("avg_turnaround", "Average turnaround time", "cpu_avg_turnaround.png"),
                                 ("avg_response", "Average response time", "cpu_avg_response.png"),
                                 ("context_switches", "Context switches", "cpu_context_switches.png")):
        series = {a: [cpu[g][a][metric] for g in groups] for a in algos}
        bar_chart(charts / fname, f"{label} by algorithm (RR quantum={QUANTUM})",
                  "time units" if metric != "context_switches" else "switches", groups, series)
        rows = [[g] + [cpu[g][a][metric] for a in algos] for g in groups]
        write_csv(tables / f"cpu_{metric}.csv", ["Dataset"] + algos, rows)
        text += [f"{label}", table(["Dataset"] + algos, rows), ""]

    # ---------- paging ----------
    paging_rows = []
    for name, refs in PAGING_STRINGS.items():
        curve = memory.faults_vs_frames(refs, 7)
        safe = name.split()[0].lower()
        line_chart(charts / f"page_faults_{safe}.png", f"Page faults vs frames - {name}",
                   "Number of frames", "Page faults", range(1, 8), curve)
        for f in range(1, 8):
            paging_rows.append([name, f] + [curve[a][f - 1] for a in curve])
    write_csv(tables / "page_faults.csv", ["String", "Frames", "FIFO", "LRU", "OPT"], paging_rows)
    summary["paging"] = paging_rows
    text += ["Page faults (all frame counts)",
             table(["String", "Frames", "FIFO", "LRU", "OPT"], paging_rows), ""]

    belady = memory.faults_vs_frames(PAGING_STRINGS["Belady"], 7)
    line_chart(charts / "belady_anomaly.png", "Belady's anomaly (reference string 1,2,3,4,1,2,5,1,2,3,4,5)",
               "Number of frames", "Page faults", range(1, 8), belady)
    summary["belady"] = belady

    # ---------- partition allocation ----------
    alloc = memory.compare_allocation([100, 500, 200, 300, 600], [212, 417, 112, 426])
    rows = [[a["algorithm"], len(a["unplaced"]), a["internal_fragmentation"], a["utilization"]]
            for a in alloc]
    write_csv(tables / "partition_allocation.csv",
              ["Strategy", "Unplaced", "Internal frag.", "Utilization %"], rows)
    summary["allocation"] = rows
    text += ["Partition allocation (partitions 100,500,200,300,600; processes 212,417,112,426)",
             table(["Strategy", "Unplaced", "Internal frag.", "Utilization %"], rows), ""]

    # ---------- disk ----------
    names = list(storage.DISK.keys())
    disk_rows, disk_series = [], {n: [] for n in names}
    for qname, (queue, head) in DISK_QUEUES.items():
        res = {r["algorithm"]: r["total_movement"] for r in storage.compare_disk(queue, head, 200)}
        disk_rows.append([qname] + [res[n] for n in names])
        for n in names:
            disk_series[n].append(res[n])
    bar_chart(charts / "disk_head_movement.png", "Total head movement by disk-scheduling algorithm",
              "cylinders", list(DISK_QUEUES.keys()), disk_series)
    write_csv(tables / "disk_head_movement.csv", ["Queue"] + names, disk_rows)
    summary["disk"] = disk_rows
    text += ["Disk head movement (200 cylinders)", table(["Queue"] + names, disk_rows), ""]

    # ---------- file allocation ----------
    files = [{"name": "a", "size": 4}, {"name": "b", "size": 6}, {"name": "c", "size": 5}]
    file_rows = []
    for r in storage.compare_file_methods(24, [2, 3, 10, 11, 12, 18], files):
        file_rows.append([r["method"], len(r["failed"]), r["free_blocks"],
                          r["largest_free_run"], r["external_fragmentation"]])
    write_csv(tables / "file_allocation.csv",
              ["Method", "Failed files", "Free blocks", "Largest free run", "External frag."], file_rows)
    summary["files"] = file_rows
    text += ["File allocation (24 blocks, files of 4, 6 and 5 blocks)",
             table(["Method", "Failed files", "Free blocks", "Largest free run", "External frag."],
                   file_rows), ""]

    write_text(out_dir("traces") / "analysis_tables.txt", "\n".join(text))
    if verbose:
        print("\n".join(text))
    return summary
