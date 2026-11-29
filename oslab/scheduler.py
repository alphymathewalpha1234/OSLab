"""CPU scheduling: FCFS, SJF, SRTF, Round Robin, Priority.

Every algorithm takes a validated process list and returns a result dict:
  algorithm, gantt [(pid, start, end)], metrics [per process],
  avg_waiting, avg_turnaround, avg_response, context_switches
"""
from collections import deque

from .validators import validate_processes, validate_quantum


def _add(gantt, pid, start, end):
    """Append a segment, merging with the previous one if contiguous."""
    if gantt and gantt[-1][0] == pid and gantt[-1][2] == start:
        gantt[-1] = (pid, gantt[-1][1], end)
    else:
        gantt.append((pid, start, end))


def _prep(procs):
    procs = validate_processes(procs)
    return [dict(p, _i=i) for i, p in enumerate(procs)]


def _result(name, procs, gantt, first, comp):
    metrics, n = [], len(procs)
    for p in procs:
        pid = p["pid"]
        tat = comp[pid] - p["arrival"]
        metrics.append({
            "pid": pid, "arrival": p["arrival"], "burst": p["burst"],
            "priority": p["priority"], "completion": comp[pid],
            "turnaround": tat, "waiting": tat - p["burst"],
            "response": first[pid] - p["arrival"],
        })
    real = [g[0] for g in gantt if g[0] != "IDLE"]
    switches = sum(1 for a, b in zip(real, real[1:]) if a != b)
    avg = lambda k: round(sum(m[k] for m in metrics) / n, 2)
    return {"algorithm": name, "gantt": gantt, "metrics": metrics,
            "avg_waiting": avg("waiting"), "avg_turnaround": avg("turnaround"),
            "avg_response": avg("response"), "context_switches": switches}


def _nonpreemptive(name, procs, key):
    procs = _prep(procs)
    remaining, time, gantt, first, comp = list(procs), 0, [], {}, {}
    while remaining:
        ready = [p for p in remaining if p["arrival"] <= time]
        if not ready:
            nxt = min(p["arrival"] for p in remaining)
            _add(gantt, "IDLE", time, nxt)
            time = nxt
            continue
        p = min(ready, key=key)
        first[p["pid"]] = time
        _add(gantt, p["pid"], time, time + p["burst"])
        time += p["burst"]
        comp[p["pid"]] = time
        remaining.remove(p)
    return _result(name, procs, gantt, first, comp)


def fcfs(procs):
    return _nonpreemptive("FCFS", procs, lambda p: (p["arrival"], p["_i"]))


def sjf(procs):
    return _nonpreemptive("SJF", procs, lambda p: (p["burst"], p["arrival"], p["_i"]))


def priority(procs):
    """Non-preemptive; a lower number means higher priority."""
    return _nonpreemptive("PRIORITY", procs,
                          lambda p: (p["priority"], p["arrival"], p["_i"]))


def srtf(procs):
    """Preemptive SJF (shortest remaining time first), 1-unit time steps."""
    procs = _prep(procs)
    rem = {p["pid"]: p["burst"] for p in procs}
    time, done, gantt, first, comp = 0, 0, [], {}, {}
    while done < len(procs):
        ready = [p for p in procs if p["arrival"] <= time and rem[p["pid"]] > 0]
        if not ready:
            nxt = min(p["arrival"] for p in procs if rem[p["pid"]] > 0)
            _add(gantt, "IDLE", time, nxt)
            time = nxt
            continue
        p = min(ready, key=lambda p: (rem[p["pid"]], p["arrival"], p["_i"]))
        first.setdefault(p["pid"], time)
        _add(gantt, p["pid"], time, time + 1)
        time += 1
        rem[p["pid"]] -= 1
        if rem[p["pid"]] == 0:
            comp[p["pid"]] = time
            done += 1
    return _result("SRTF", procs, gantt, first, comp)


def round_robin(procs, quantum=4):
    quantum = validate_quantum(quantum)
    procs = _prep(procs)
    order = sorted(procs, key=lambda p: (p["arrival"], p["_i"]))
    rem = {p["pid"]: p["burst"] for p in procs}
    queue, idx, time, done = deque(), 0, 0, 0
    gantt, first, comp = [], {}, {}

    def admit(upto):
        nonlocal idx
        while idx < len(order) and order[idx]["arrival"] <= upto:
            queue.append(order[idx])
            idx += 1

    admit(0)
    while done < len(procs):
        if not queue:
            nxt = order[idx]["arrival"]
            _add(gantt, "IDLE", time, nxt)
            time = nxt
            admit(time)
            continue
        p = queue.popleft()
        run = min(quantum, rem[p["pid"]])
        first.setdefault(p["pid"], time)
        _add(gantt, p["pid"], time, time + run)
        time += run
        rem[p["pid"]] -= run
        admit(time)                       # new arrivals queue before the preempted job
        if rem[p["pid"]] > 0:
            queue.append(p)
        else:
            comp[p["pid"]] = time
            done += 1
    return _result(f"RR(q={quantum})", procs, gantt, first, comp)


ALGORITHMS = {
    "FCFS": fcfs, "SJF": sjf, "SRTF": srtf, "PRIORITY": priority,
}


def run_all(procs, quantum=4):
    """Run every scheduling algorithm on the same workload."""
    results = [fcfs(procs), sjf(procs), srtf(procs),
               round_robin(procs, quantum), priority(procs)]
    return results
