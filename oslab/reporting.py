"""Shared reporting layer: logger, text tables, Gantt chart, CSV and charts."""
import csv
import logging
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def log_dir():
    return Path(os.environ.get("OSLAB_LOG_DIR", ROOT / "logs"))


def out_dir(*parts):
    base = Path(os.environ.get("OSLAB_OUT_DIR", ROOT / "outputs"))
    path = base.joinpath(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_logger():
    """One activity log shared by every module (logs/activity.log)."""
    logger = logging.getLogger("oslab")
    target = log_dir() / "activity.log"
    if logger.handlers and getattr(logger, "_target", None) == target:
        return logger
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    target.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(target, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s",
                                           "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger._target = target
    return logger


# ---------------- text output ----------------
def table(headers, rows):
    rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(str(h))
              for i, h in enumerate(headers)]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = lambda cells: "| " + " | ".join(str(c).ljust(w) for c, w in zip(cells, widths)) + " |"
    return "\n".join([line, fmt(headers), line] + [fmt(r) for r in rows] + [line])


def gantt_text(gantt):
    bar, ticks = "|", ""
    for pid, s, e in gantt:
        width = max(len(pid) + 2, 5)
        bar += pid.center(width) + "|"
        ticks += str(s).ljust(width + 1)
    ticks += str(gantt[-1][2])
    return bar + "\n" + ticks


def schedule_report(res):
    rows = [[m["pid"], m["arrival"], m["burst"], m["completion"],
             m["turnaround"], m["waiting"], m["response"]] for m in res["metrics"]]
    text = [f"== {res['algorithm']} ==",
            table(["PID", "Arrival", "Burst", "Completion", "TAT", "Waiting", "Response"], rows),
            "Gantt chart:", gantt_text(res["gantt"]),
            f"Avg waiting={res['avg_waiting']}  Avg turnaround={res['avg_turnaround']}  "
            f"Avg response={res['avg_response']}  Context switches={res['context_switches']}"]
    return "\n".join(text)


def paging_report(res):
    rows = [[i + 1, t["ref"], " ".join(map(str, t["frames"])),
             "FAULT" if t["fault"] else "hit",
             "-" if t["evicted"] is None else t["evicted"]]
            for i, t in enumerate(res["trace"])]
    return "\n".join([
        f"== {res['algorithm']} page replacement, {res['frames']} frames ==",
        table(["Step", "Ref", "Frames", "Result", "Evicted"], rows),
        f"Faults={res['faults']}  Hits={res['hits']}  Fault rate={res['fault_rate']}"])


def allocation_report(res):
    rows = []
    for p in res["placement"]:
        if p["partition"] is None:
            rows.append([f"P{p['process']}", p["size"], "NOT PLACED", "-", "-"])
        else:
            rows.append([f"P{p['process']}", p["size"], f"partition {p['partition']}",
                         p["partition_size"], p["internal_fragmentation"]])
    return "\n".join([
        f"== {res['algorithm']} ==",
        table(["Process", "Size", "Placed in", "Part. size", "Internal frag."], rows),
        f"Total internal fragmentation={res['internal_fragmentation']}  "
        f"Utilization={res['utilization']}%"])


def safety_report(res):
    lines = ["== Banker's safety algorithm =="]
    for s in res["steps"]:
        lines.append(f"{s['process']}: need={s['need']} <= work={s['work_before']} -> finishes")
    if res["safe"]:
        lines.append("SAFE state. Safe sequence: " + " -> ".join(res["sequence"]))
    else:
        lines.append("UNSAFE state. Processes that cannot finish: " + ", ".join(res["stuck"]))
    return "\n".join(lines)


def disk_report(res):
    return "\n".join([
        f"== {res['algorithm']} ==",
        "Head path : " + " -> ".join(map(str, res["head_path"])),
        "Service   : " + ", ".join(map(str, res["service_order"])),
        f"Total head movement = {res['total_movement']} cylinders"])


def file_report(res):
    rows = []
    for name, a in res["allocations"].items():
        detail = a.get("chain") or (f"start={a['start']} len={a['length']}" if "start" in a
                                    else f"index={a['index_block']} data={a['data_blocks']}")
        rows.append([name, detail])
    for name in res["failed"]:
        rows.append([name, "FAILED - not enough space"])
    return "\n".join([
        f"== {res['method']} allocation ==",
        table(["File", "Blocks"], rows),
        f"Bitmap (1=used): {res['bitmap']}",
        f"Free blocks={res['free_blocks']}  Largest free run={res['largest_free_run']}  "
        f"External fragmentation={res['external_fragmentation']}"])


# ---------------- files ----------------
def write_csv(path, headers, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)
    return path


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def bar_chart(path, title, ylabel, groups, series, annotate=True):
    """groups: x labels; series: {name: [value per group]}."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5))
    n = len(series)
    width = 0.8 / n
    for k, (name, vals) in enumerate(series.items()):
        xs = [i + (k - (n - 1) / 2) * width for i in range(len(groups))]
        bars = ax.bar(xs, vals, width, label=name)
        if annotate:
            for b, v in zip(bars, vals):
                ax.annotate(f"{v:g}", (b.get_x() + b.get_width() / 2, b.get_height()),
                            ha="center", va="bottom", fontsize=7)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def line_chart(path, title, xlabel, ylabel, xs, series, markers=True):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5))
    for name, vals in series.items():
        ax.plot(xs, vals, marker="o" if markers else None, label=name)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_xticks(list(xs))
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
