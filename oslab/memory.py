"""Memory management: page replacement (FIFO/LRU/OPT) and
fixed-partition allocation (first/best/worst fit)."""
from .validators import (validate_frames, validate_partitions,
                         validate_reference_string)

INF = float("inf")


def _replace(name, refs, frames, choose_victim):
    refs = validate_reference_string(refs)
    frames = validate_frames(frames)
    mem, trace, faults = [], [], 0
    for t, page in enumerate(refs):
        fault, evicted = False, None
        if page not in mem:
            fault = True
            faults += 1
            if len(mem) < frames:
                mem.append(page)
            else:
                v = choose_victim(mem, refs, t)
                evicted = mem[v]
                mem[v] = page
        trace.append({"ref": page, "frames": list(mem),
                      "fault": fault, "evicted": evicted})
    return {"algorithm": name, "frames": frames, "faults": faults,
            "hits": len(refs) - faults,
            "fault_rate": round(faults / len(refs), 3), "trace": trace}


def fifo(refs, frames):
    # FIFO: the frame list is kept in arrival order, victim = oldest = index 0
    # but we overwrite in place, so track arrival order with a queue.
    refs_v = validate_reference_string(refs)
    frames = validate_frames(frames)
    mem, queue, trace, faults = [], [], [], 0
    for page in refs_v:
        fault, evicted = False, None
        if page not in mem:
            fault = True
            faults += 1
            if len(mem) < frames:
                mem.append(page)
            else:
                evicted = queue.pop(0)
                mem[mem.index(evicted)] = page
            queue.append(page)
        trace.append({"ref": page, "frames": list(mem),
                      "fault": fault, "evicted": evicted})
    return {"algorithm": "FIFO", "frames": frames, "faults": faults,
            "hits": len(refs_v) - faults,
            "fault_rate": round(faults / len(refs_v), 3), "trace": trace}


def lru(refs, frames):
    def victim(mem, refs, t):
        last = {p: max(i for i in range(t) if refs[i] == p) for p in mem}
        return min(range(len(mem)), key=lambda k: last[mem[k]])
    return _replace("LRU", refs, frames, victim)


def opt(refs, frames):
    def victim(mem, refs, t):
        def next_use(p):
            for i in range(t + 1, len(refs)):
                if refs[i] == p:
                    return i
            return INF
        return max(range(len(mem)), key=lambda k: (next_use(mem[k]), -k))
    return _replace("OPT", refs, frames, victim)


PAGING = {"FIFO": fifo, "LRU": lru, "OPT": opt}


def compare_paging(refs, frames):
    return [fifo(refs, frames), lru(refs, frames), opt(refs, frames)]


def faults_vs_frames(refs, max_frames):
    """{algorithm: [faults for 1..max_frames frames]} for plotting."""
    out = {}
    for name, fn in PAGING.items():
        out[name] = [fn(refs, f)["faults"] for f in range(1, max_frames + 1)]
    return out


# ---------------- contiguous partition allocation ----------------
def allocate(strategy, partitions, processes):
    """Fixed partitions; each partition holds at most one process."""
    parts, procs = validate_partitions(partitions, processes)
    free = list(range(len(parts)))
    placement, unplaced = [], []
    for i, size in enumerate(procs):
        fits = [j for j in free if parts[j] >= size]
        if not fits:
            unplaced.append(i)
            placement.append({"process": i, "size": size, "partition": None})
            continue
        if strategy == "first":
            j = fits[0]
        elif strategy == "best":
            j = min(fits, key=lambda k: (parts[k], k))
        elif strategy == "worst":
            j = max(fits, key=lambda k: (parts[k], -k))
        else:
            raise ValueError("strategy must be first, best or worst")
        free.remove(j)
        placement.append({"process": i, "size": size, "partition": j,
                          "partition_size": parts[j],
                          "internal_fragmentation": parts[j] - size})
    placed = [p for p in placement if p["partition"] is not None]
    frag = sum(p["internal_fragmentation"] for p in placed)
    used = sum(p["size"] for p in placed)
    return {"algorithm": f"{strategy}-fit", "placement": placement,
            "unplaced": unplaced, "internal_fragmentation": frag,
            "utilization": round(100 * used / sum(parts), 1)}


def compare_allocation(partitions, processes):
    return [allocate(s, partitions, processes) for s in ("first", "best", "worst")]
