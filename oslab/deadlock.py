"""Deadlock handling: Banker's safety algorithm, resource-request algorithm
and deadlock detection."""
from .validators import (ValidationError, validate_banker, validate_int_list,
                         validate_request)


def need_matrix(maximum, allocation):
    return [[m - a for m, a in zip(rm, ra)] for rm, ra in zip(maximum, allocation)]


def safety(available, maximum, allocation):
    avail, mx, al = validate_banker(available, maximum, allocation)
    need = need_matrix(mx, al)
    n = len(mx)
    work, finished, seq, steps = list(avail), [False] * n, [], []
    progress = True
    while progress:
        progress = False
        for i in range(n):
            if not finished[i] and all(nd <= w for nd, w in zip(need[i], work)):
                steps.append({"process": f"P{i}", "need": need[i],
                              "work_before": list(work)})
                work = [w + a for w, a in zip(work, al[i])]
                finished[i] = True
                seq.append(f"P{i}")
                progress = True
    return {"safe": all(finished), "sequence": seq if all(finished) else seq,
            "stuck": [f"P{i}" for i, f in enumerate(finished) if not f],
            "need": need, "steps": steps, "final_work": work}


def request_resources(pid, vector, available, maximum, allocation):
    avail, mx, al = validate_banker(available, maximum, allocation)
    pid, req = validate_request(pid, vector, len(mx), len(avail))
    need = need_matrix(mx, al)
    if any(r > nd for r, nd in zip(req, need[pid])):
        return {"granted": False, "reason": f"P{pid} exceeded its maximum claim"}
    if any(r > av for r, av in zip(req, avail)):
        return {"granted": False, "reason": f"resources not available, P{pid} must wait"}
    new_avail = [av - r for av, r in zip(avail, req)]
    new_al = [row[:] for row in al]
    new_al[pid] = [a + r for a, r in zip(new_al[pid], req)]
    check = safety(new_avail, mx, new_al)
    if check["safe"]:
        return {"granted": True, "reason": "state stays safe",
                "sequence": check["sequence"], "available": new_avail}
    return {"granted": False, "reason": "granting would leave the system unsafe"}


def detect(available, allocation, request):
    """Deadlock detection (no max matrix): processes whose outstanding
    request can never be satisfied are deadlocked."""
    avail = validate_int_list(available, "available", lo=0)
    if len(allocation) != len(request) or not allocation:
        raise ValidationError("allocation and request need the same number of rows")
    al = [validate_int_list(r, "allocation row", lo=0) for r in allocation]
    rq = [validate_int_list(r, "request row", lo=0) for r in request]
    if any(len(r) != len(avail) for r in al + rq):
        raise ValidationError("matrix columns must match available vector")
    n = len(al)
    work = list(avail)
    finish = [all(a == 0 for a in al[i]) for i in range(n)]
    changed = True
    while changed:
        changed = False
        for i in range(n):
            if not finish[i] and all(r <= w for r, w in zip(rq[i], work)):
                work = [w + a for w, a in zip(work, al[i])]
                finish[i] = True
                changed = True
    dead = [f"P{i}" for i, f in enumerate(finish) if not f]
    return {"deadlocked": bool(dead), "processes": dead}
