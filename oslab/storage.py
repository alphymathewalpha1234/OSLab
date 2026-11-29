"""Storage: disk scheduling (Unit 3) and file allocation / free-space
management (Unit 4)."""
from .validators import validate_disk, validate_files


# ---------------- disk scheduling ----------------
def _finish(name, head, path, order):
    total = sum(abs(a - b) for a, b in zip(path, path[1:]))
    return {"algorithm": name, "head_path": path, "service_order": order,
            "total_movement": total}


def _split(queue, head):
    up = sorted(r for r in queue if r >= head)
    down = sorted((r for r in queue if r < head), reverse=True)
    return up, down


def disk_fcfs(queue, head, cylinders, direction="up"):
    q, head, _, _ = validate_disk(queue, head, cylinders, direction)
    return _finish("FCFS", head, [head] + q, q)


def disk_sstf(queue, head, cylinders, direction="up"):
    q, head, _, _ = validate_disk(queue, head, cylinders, direction)
    pending, cur, order = list(q), head, []
    while pending:
        nxt = min(pending, key=lambda r: (abs(r - cur), r))
        pending.remove(nxt)
        order.append(nxt)
        cur = nxt
    return _finish("SSTF", head, [head] + order, order)


def disk_scan(queue, head, cylinders, direction="up"):
    q, head, cyl, direction = validate_disk(queue, head, cylinders, direction)
    up, down = _split(q, head)
    if direction == "up":
        path = [head] + up + [cyl - 1] + down
        order = up + down
    else:
        down_first = sorted((r for r in q if r <= head), reverse=True)
        up_after = sorted(r for r in q if r > head)
        path = [head] + down_first + [0] + up_after
        order = down_first + up_after
    return _finish("SCAN", head, path, order)


def disk_cscan(queue, head, cylinders, direction="up"):
    q, head, cyl, direction = validate_disk(queue, head, cylinders, direction)
    up, _ = _split(q, head)
    low = sorted(r for r in q if r < head)
    if direction == "up":
        path = [head] + up + [cyl - 1] + ([0] + low if low else [])
        order = up + low
    else:
        down = sorted((r for r in q if r <= head), reverse=True)
        high = sorted((r for r in q if r > head), reverse=True)
        path = [head] + down + [0] + ([cyl - 1] + high if high else [])
        order = down + high
    return _finish("C-SCAN", head, path, order)


def disk_look(queue, head, cylinders, direction="up"):
    q, head, _, direction = validate_disk(queue, head, cylinders, direction)
    up, down = _split(q, head)
    if direction == "up":
        order = up + down
    else:
        down_first = sorted((r for r in q if r <= head), reverse=True)
        up_after = sorted(r for r in q if r > head)
        order = down_first + up_after
    return _finish("LOOK", head, [head] + order, order)


def disk_clook(queue, head, cylinders, direction="up"):
    q, head, _, direction = validate_disk(queue, head, cylinders, direction)
    up, _ = _split(q, head)
    low = sorted(r for r in q if r < head)
    if direction == "up":
        order = up + low
    else:
        down = sorted((r for r in q if r <= head), reverse=True)
        high = sorted((r for r in q if r > head), reverse=True)
        order = down + high
    return _finish("C-LOOK", head, [head] + order, order)


DISK = {"FCFS": disk_fcfs, "SSTF": disk_sstf, "SCAN": disk_scan,
        "C-SCAN": disk_cscan, "LOOK": disk_look, "C-LOOK": disk_clook}


def compare_disk(queue, head, cylinders, direction="up"):
    return [fn(queue, head, cylinders, direction) for fn in DISK.values()]


# ---------------- file allocation (Unit 4) ----------------
def _free_blocks(total, used):
    u = set(used)
    return [b for b in range(total) if b not in u]


def free_runs(total, used):
    """Contiguous free runs as (start, length)."""
    runs, start = [], None
    u = set(used)
    for b in range(total + 1):
        free = b < total and b not in u
        if free and start is None:
            start = b
        elif not free and start is not None:
            runs.append((start, b - start))
            start = None
    return runs


def bitmap(total, used):
    u = set(used)
    return "".join("1" if b in u else "0" for b in range(total))  # 1 = allocated


def allocate_files(method, total_blocks, used, files):
    """method: contiguous | linked | indexed (files placed in the given order)."""
    total, used, files = validate_files(total_blocks, used, files)
    used_now = set(used)
    allocations, failed = {}, []
    for f in files:
        free = _free_blocks(total, sorted(used_now))
        if method == "contiguous":
            run = next(((s, l) for s, l in free_runs(total, sorted(used_now))
                        if l >= f["size"]), None)
            if run is None:
                failed.append(f["name"])
                continue
            blocks = list(range(run[0], run[0] + f["size"]))
            allocations[f["name"]] = {"blocks": blocks, "start": run[0],
                                      "length": f["size"]}
        elif method == "linked":
            if len(free) < f["size"]:
                failed.append(f["name"])
                continue
            blocks = free[:f["size"]]
            allocations[f["name"]] = {"blocks": blocks,
                                      "chain": " -> ".join(map(str, blocks)) + " -> nil"}
        elif method == "indexed":
            if len(free) < f["size"] + 1:      # one extra block holds the index
                failed.append(f["name"])
                continue
            index, data = free[0], free[1:f["size"] + 1]
            blocks = [index] + data
            allocations[f["name"]] = {"blocks": blocks, "index_block": index,
                                      "data_blocks": data}
        else:
            raise ValueError("method must be contiguous, linked or indexed")
        used_now.update(blocks)
    final_used = sorted(used_now)
    runs = free_runs(total, final_used)
    free_total = total - len(final_used)
    largest = max((l for _, l in runs), default=0)
    return {"method": method, "allocations": allocations, "failed": failed,
            "bitmap": bitmap(total, final_used), "free_blocks": free_total,
            "largest_free_run": largest,
            "external_fragmentation": free_total - largest}


def compare_file_methods(total_blocks, used, files):
    return [allocate_files(m, total_blocks, used, files)
            for m in ("contiguous", "linked", "indexed")]
