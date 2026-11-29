#!/usr/bin/env python3
"""OSLab - Integrated OS Resource-Management Simulator (menu application).

Usage:
    python3 main.py                 interactive menu (uses data/sample_input.json)
    python3 main.py --data FILE     use another JSON dataset
    python3 main.py --auto          run every module non-interactively, write traces
"""
import argparse
import json
import sys
from pathlib import Path

from oslab import analysis, deadlock, memory, scheduler, storage
from oslab.bash_bridge import BashError, log_summary, system_info
from oslab.reporting import (allocation_report, disk_report, file_report,
                             get_logger, out_dir, paging_report,
                             safety_report, schedule_report, table, write_text)
from oslab.validators import (ValidationError, validate_banker, validate_int, validate_int_list,
                              validate_processes)

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT / "data" / "sample_input.json"
log = get_logger()


class QuitProgram(Exception):
    """Raised when input ends (EOF) so the menu can exit cleanly."""


# =====================================================================
# Dataset loading
# =====================================================================
def load_dataset(path):
    path = Path(path)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise ValidationError(f"dataset file not found: {path}")
    except json.JSONDecodeError as exc:
        raise ValidationError(f"dataset is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ValidationError("dataset must be a JSON object")
    log.info(f"DATASET loaded {path}")
    return data


def section(data, *keys):
    node = data
    for k in keys:
        if not isinstance(node, dict) or k not in node:
            raise ValidationError(f"dataset is missing '{'/'.join(keys)}'")
        node = node[k]
    return node


# =====================================================================
# Report builders (shared by the menu and --auto)
# =====================================================================
def report_scheduling(procs, quantum, only=None):
    results = scheduler.run_all(procs, quantum)
    if only:
        results = [r for r in results if r["algorithm"].split("(")[0] == only]
    parts = [schedule_report(r) for r in results]
    rows = [[r["algorithm"], r["avg_waiting"], r["avg_turnaround"],
             r["avg_response"], r["context_switches"]] for r in results]
    parts.append("Comparison\n" + table(
        ["Algorithm", "Avg wait", "Avg TAT", "Avg response", "Ctx switches"], rows))
    log.info(f"SCHEDULING {len(procs)} processes, quantum={quantum}, only={only}")
    return "\n\n".join(parts)


def report_paging(refs, frames):
    results = memory.compare_paging(refs, frames)
    parts = [paging_report(r) for r in results]
    rows = [[r["algorithm"], r["faults"], r["hits"], r["fault_rate"]] for r in results]
    parts.append("Comparison\n" + table(["Algorithm", "Faults", "Hits", "Fault rate"], rows))
    log.info(f"PAGING {len(refs)} refs, frames={frames}")
    return "\n\n".join(parts)


def report_allocation(partitions, processes):
    results = memory.compare_allocation(partitions, processes)
    parts = [allocation_report(r) for r in results]
    log.info(f"ALLOCATION partitions={partitions} processes={processes}")
    return "\n\n".join(parts)


def report_deadlock(avail, mx, al, requests=(), detection=None):
    parts = [f"Need matrix: {deadlock.need_matrix(mx, al)}",
             safety_report(deadlock.safety(avail, mx, al))]
    avail, al = list(avail), [row[:] for row in al]
    for rq in requests:
        res = deadlock.request_resources(rq["pid"], rq["vector"], avail, mx, al)
        head = f"Request P{rq['pid']} {rq['vector']}: "
        if res["granted"]:
            parts.append(head + "GRANTED (" + res["reason"] + "), safe sequence "
                         + " -> ".join(res["sequence"]))
            avail = res["available"]
            al[rq["pid"]] = [a + r for a, r in zip(al[rq["pid"]], rq["vector"])]
        else:
            parts.append(head + "DENIED - " + res["reason"])
    if detection:
        d = deadlock.detect(detection["available"], detection["allocation"], detection["request"])
        parts.append("Deadlock detection: " + (
            "DEADLOCK among " + ", ".join(d["processes"]) if d["deadlocked"] else "no deadlock"))
    log.info(f"DEADLOCK banker n={len(mx)} requests={len(list(requests))}")
    return "\n\n".join(parts)


def report_disk(queue, head, cylinders, direction):
    results = storage.compare_disk(queue, head, cylinders, direction)
    parts = [disk_report(r) for r in results]
    rows = [[r["algorithm"], r["total_movement"]] for r in results]
    parts.append("Comparison\n" + table(["Algorithm", "Total movement"], rows))
    log.info(f"DISK queue={len(queue)} head={head} cylinders={cylinders}")
    return "\n\n".join(parts)


def report_files(total, used, files):
    total, used, files = storage.validate_files(total, used, files)
    runs = storage.free_runs(total, used)
    parts = [f"Disk of {total} blocks. Bitmap before (1=used): {storage.bitmap(total, used)}",
             "Free list (start,length): " + ", ".join(f"({s},{l})" for s, l in runs)]
    for r in storage.compare_file_methods(total, used, files):
        parts.append(file_report(r))
    log.info(f"FILES total_blocks={total} files={len(files)}")
    return "\n\n".join(parts)


# =====================================================================
# Input helpers (every loop re-prompts on bad input)
# =====================================================================
def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise QuitProgram


def _retry(fn, label):
    while True:
        try:
            return fn()
        except ValidationError as exc:
            print(f"  Invalid input: {exc}. Please try again.")
            log.error(f"VALIDATION {label}: {exc}")


def ask_int(prompt, lo=None, hi=None):
    return _retry(lambda: validate_int(ask(prompt), prompt.strip(": "), lo, hi), "int")


def ask_list(prompt, lo=None, allow_empty=False):
    def go():
        raw = ask(prompt).replace(",", " ").split()
        return validate_int_list(raw, "values", lo=lo, allow_empty=allow_empty)
    return _retry(go, "list")


def ask_menu(title, options):
    print(f"\n--- {title} ---")
    for key, text in options:
        print(f"  {key}) {text}")
    valid = {k for k, _ in options}
    while True:
        choice = ask("Choose: ")
        if choice in valid:
            return choice
        print("  Please pick one of:", ", ".join(sorted(valid)))
        log.warning(f"MENU invalid choice {choice!r}")


# ---------------- manual entry ----------------
def manual_processes():
    n = ask_int("Number of processes (1-20): ", 1, 20)
    procs = []
    for i in range(n):
        def one(i=i):                      # re-prompts only the line that was wrong
            vals = ask_list(f"  P{i + 1}: arrival burst [priority]: ", lo=0)
            if len(vals) not in (2, 3):
                raise ValidationError("enter 2 or 3 numbers")
            return validate_processes([{"pid": f"P{i + 1}", "arrival": vals[0],
                                        "burst": vals[1],
                                        "priority": vals[2] if len(vals) == 3 else 0}])[0]
        procs.append(_retry(one, "process"))
    return procs


def manual_banker():
    def go():
        n = ask_int("Number of processes (1-10): ", 1, 10)
        m = ask_int("Number of resource types (1-6): ", 1, 6)
        avail = ask_list(f"Available vector ({m} values): ", lo=0)
        mx, al = [], []
        for i in range(n):
            mx.append(ask_list(f"  P{i} max ({m} values): ", lo=0))
            al.append(ask_list(f"  P{i} allocation ({m} values): ", lo=0))
        validate_banker(avail, mx, al)
        return avail, mx, al
    return _retry(go, "banker")


def manual_files():
    def go():
        total = ask_int("Total disk blocks (1-200): ", 1, 200)
        used = ask_list("Already-used block numbers (blank for none): ", lo=0, allow_empty=True)
        n = ask_int("Number of files (1-10): ", 1, 10)
        files = []
        for i in range(n):
            files.append({"name": f"F{i + 1}", "size": ask_int(f"  F{i + 1} size in blocks: ", 1)})
        storage.validate_files(total, used, files)
        return total, used, files
    return _retry(go, "files")


# =====================================================================
# Menu sections
# =====================================================================
def source(title):
    return ask_menu(title, [("1", "Use the dataset"), ("2", "Enter values manually"),
                            ("0", "Back")])


def menu_scheduling(data):
    c = source("CPU scheduling")
    if c == "0":
        return
    if c == "1":
        procs = validate_processes(section(data, "processes"))
        quantum = scheduler.validate_quantum(data.get("quantum", 4))
    else:
        procs = manual_processes()
        quantum = _retry(lambda: scheduler.validate_quantum(ask("Time quantum: ")), "quantum")
    print("\n" + report_scheduling(procs, quantum))


def menu_memory(data):
    c = ask_menu("Memory management", [
        ("1", "Page replacement (FIFO / LRU / OPT) - dataset"),
        ("2", "Page replacement - manual entry"),
        ("3", "Partition allocation (first/best/worst fit) - dataset"),
        ("4", "Partition allocation - manual entry"), ("0", "Back")])
    if c == "0":
        return
    mem = None if c in ("2", "4") else section(data, "memory")
    if c == "1":
        print("\n" + report_paging(mem["reference_string"], mem["frames"]))
    elif c == "2":
        refs = ask_list("Reference string (numbers): ", lo=0)
        frames = ask_int("Frames (1-64): ", 1, 64)
        print("\n" + report_paging(refs, frames))
    elif c == "3":
        print("\n" + report_allocation(mem["partitions"], mem["process_sizes"]))
    else:
        parts = ask_list("Partition sizes: ", lo=1)
        procs = ask_list("Process sizes: ", lo=1)
        print("\n" + report_allocation(parts, procs))


def menu_deadlock(data):
    c = source("Deadlock (Banker's algorithm)")
    if c == "0":
        return
    if c == "1":
        d = section(data, "deadlock")
        print("\n" + report_deadlock(d["available"], d["max"], d["allocation"],
                                     d.get("requests", []), d.get("detection")))
    else:
        avail, mx, al = manual_banker()
        reqs = []
        if ask("Make a resource request? (y/n): ").lower().startswith("y"):
            pid = ask_int(f"Requesting process (0-{len(mx) - 1}): ", 0, len(mx) - 1)
            vec = ask_list(f"Request vector ({len(avail)} values): ", lo=0)
            reqs.append({"pid": pid, "vector": vec})
        print("\n" + report_deadlock(avail, mx, al, reqs))


def menu_storage(data):
    c = ask_menu("Storage", [("1", "Disk scheduling - dataset"), ("2", "Disk scheduling - manual"),
                             ("3", "File allocation - dataset"), ("4", "File allocation - manual"),
                             ("0", "Back")])
    if c == "0":
        return
    if c == "1":
        s = section(data, "storage")
        print("\n" + report_disk(s["queue"], s["head"], s["cylinders"], s.get("direction", "up")))
    elif c == "2":
        cyl = ask_int("Number of cylinders (2+): ", 2)
        head = ask_int(f"Head position (0-{cyl - 1}): ", 0, cyl - 1)
        queue = ask_list(f"Request queue (0-{cyl - 1}): ", lo=0)
        direction = ""
        while direction not in ("up", "down"):
            direction = ask("Initial direction (up/down): ").lower()
        print("\n" + report_disk(queue, head, cyl, direction))
    elif c == "3":
        f = section(data, "storage", "files")
        print("\n" + report_files(f["total_blocks"], f["used"], f["list"]))
    else:
        total, used, files = manual_files()
        print("\n" + report_files(total, used, files))


def menu_analysis():
    print("Generating tables and charts (takes a few seconds)...")
    analysis.run_all(verbose=True)
    print(f"\nCharts saved in {out_dir('charts')}")
    log.info("ANALYSIS full run completed")


def menu_bash(kind):
    try:
        print("\n" + (system_info() if kind == "sys" else log_summary()))
        log.info(f"BASH {kind} helper ran")
    except BashError as exc:
        print(f"Bash helper problem: {exc}")
        log.error(f"BASH {exc}")


def interactive(data):
    log.info("SESSION started")
    while True:
        try:
            choice = ask_menu("OSLab - Main menu", [
                ("1", "CPU scheduling"), ("2", "Memory management"),
                ("3", "Deadlock (Banker's)"), ("4", "Storage (disk + files)"),
                ("5", "Run full analysis (tables and charts)"),
                ("6", "System info (Bash)"), ("7", "Activity-log summary (Bash)"),
                ("0", "Exit")])
            log.info(f"MENU choice={choice}")
            if choice == "0":
                break
            if choice == "1":
                menu_scheduling(data)
            elif choice == "2":
                menu_memory(data)
            elif choice == "3":
                menu_deadlock(data)
            elif choice == "4":
                menu_storage(data)
            elif choice == "5":
                menu_analysis()
            elif choice == "6":
                menu_bash("sys")
            elif choice == "7":
                menu_bash("log")
        except QuitProgram:
            print("\nInput closed - exiting.")
            break
        except ValidationError as exc:
            print(f"Input problem: {exc}")
            log.error(f"VALIDATION {exc}")
        except Exception as exc:          # last-resort guard: keep the menu alive
            print(f"Unexpected error ({type(exc).__name__}): {exc}")
            log.error(f"UNEXPECTED {type(exc).__name__}: {exc}")
    log.info("SESSION ended")
    print("Goodbye.")


# =====================================================================
# Non-interactive run
# =====================================================================
def auto(data):
    traces = out_dir("traces")
    procs = validate_processes(section(data, "processes"))
    q = scheduler.validate_quantum(data.get("quantum", 4))
    mem, dl, st = section(data, "memory"), section(data, "deadlock"), section(data, "storage")
    jobs = {
        "scheduling.txt": report_scheduling(procs, q),
        "paging.txt": report_paging(mem["reference_string"], mem["frames"]),
        "partition_allocation.txt": report_allocation(mem["partitions"], mem["process_sizes"]),
        "deadlock.txt": report_deadlock(dl["available"], dl["max"], dl["allocation"],
                                        dl.get("requests", []), dl.get("detection")),
        "disk.txt": report_disk(st["queue"], st["head"], st["cylinders"], st.get("direction", "up")),
        "file_allocation.txt": report_files(st["files"]["total_blocks"], st["files"]["used"],
                                            st["files"]["list"]),
    }
    for name, text in jobs.items():
        write_text(traces / name, text)
        print(f"\n######## {name} ########\n{text}")
    analysis.run_all(verbose=False)
    log.info("AUTO run completed")
    print(f"\nAutomatic run complete. Traces: {traces}  Charts: {out_dir('charts')}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="OSLab integrated OS simulator")
    ap.add_argument("--data", default=str(DEFAULT_DATA), help="JSON dataset path")
    ap.add_argument("--auto", action="store_true", help="run all modules non-interactively")
    args = ap.parse_args(argv)
    try:
        data = load_dataset(args.data)
        if args.auto:
            auto(data)
        else:
            interactive(data)
    except ValidationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        log.error(f"STARTUP {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
