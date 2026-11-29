"""Central input validation. Every module's input passes through here."""


class ValidationError(Exception):
    """Raised for any invalid user or dataset input."""


def _to_int(value, name):
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be an integer, got {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            pass
    raise ValidationError(f"{name} must be an integer, got {value!r}")


def validate_int(value, name, lo=None, hi=None):
    v = _to_int(value, name)
    if lo is not None and v < lo:
        raise ValidationError(f"{name} must be >= {lo}, got {v}")
    if hi is not None and v > hi:
        raise ValidationError(f"{name} must be <= {hi}, got {v}")
    return v


def validate_int_list(values, name, lo=None, hi=None, allow_empty=False):
    if not isinstance(values, (list, tuple)):
        raise ValidationError(f"{name} must be a list")
    if not values and not allow_empty:
        raise ValidationError(f"{name} must not be empty")
    return [validate_int(v, f"{name}[{i}]", lo, hi) for i, v in enumerate(values)]


# ---------------- scheduling ----------------
def validate_processes(procs):
    if not isinstance(procs, list) or not procs:
        raise ValidationError("process list is empty")
    seen, out = set(), []
    for p in procs:
        if not isinstance(p, dict):
            raise ValidationError("each process must be an object")
        for key in ("pid", "arrival", "burst"):
            if key not in p:
                raise ValidationError(f"process is missing '{key}'")
        pid = str(p["pid"]).strip()
        if not pid:
            raise ValidationError("PID must not be blank")
        if pid in seen:
            raise ValidationError(f"duplicate PID {pid}")
        seen.add(pid)
        out.append({
            "pid": pid,
            "arrival": validate_int(p["arrival"], f"{pid} arrival", lo=0),
            "burst": validate_int(p["burst"], f"{pid} burst", lo=1),
            "priority": validate_int(p.get("priority", 0), f"{pid} priority"),
        })
    return out


def validate_quantum(q):
    return validate_int(q, "time quantum", lo=1)


# ---------------- memory ----------------
def validate_frames(n):
    return validate_int(n, "frames", lo=1, hi=64)


def validate_reference_string(refs):
    return validate_int_list(refs, "reference string", lo=0)


def validate_partitions(sizes, procs):
    return (validate_int_list(sizes, "partition sizes", lo=1),
            validate_int_list(procs, "process sizes", lo=1))


# ---------------- deadlock ----------------
def validate_banker(available, maximum, allocation):
    avail = validate_int_list(available, "available", lo=0)
    m = len(avail)
    if not maximum or not allocation:
        raise ValidationError("max and allocation matrices must not be empty")
    if len(maximum) != len(allocation):
        raise ValidationError("max and allocation must have the same number of rows")
    mx, al = [], []
    for i, (rm, ra) in enumerate(zip(maximum, allocation)):
        rm = validate_int_list(rm, f"max[{i}]", lo=0)
        ra = validate_int_list(ra, f"allocation[{i}]", lo=0)
        if len(rm) != m or len(ra) != m:
            raise ValidationError(f"row {i}: expected {m} resource columns")
        if any(a > x for a, x in zip(ra, rm)):
            raise ValidationError(f"row {i}: allocation exceeds max claim")
        mx.append(rm)
        al.append(ra)
    return avail, mx, al


def validate_request(pid, vector, n_procs, n_res):
    pid = validate_int(pid, "request pid", lo=0, hi=n_procs - 1)
    vec = validate_int_list(vector, "request", lo=0)
    if len(vec) != n_res:
        raise ValidationError(f"request needs {n_res} values, got {len(vec)}")
    return pid, vec


# ---------------- storage ----------------
def validate_disk(queue, head, cylinders, direction="up"):
    cyl = validate_int(cylinders, "cylinders", lo=2)
    hd = validate_int(head, "head position", lo=0, hi=cyl - 1)
    q = validate_int_list(queue, "request queue", lo=0, hi=cyl - 1)
    if direction not in ("up", "down"):
        raise ValidationError("direction must be 'up' or 'down'")
    return q, hd, cyl, direction


def validate_files(total_blocks, used, files):
    total = validate_int(total_blocks, "total blocks", lo=1)
    used = validate_int_list(used, "used blocks", lo=0, hi=total - 1, allow_empty=True)
    if len(set(used)) != len(used):
        raise ValidationError("used blocks contain duplicates")
    if not isinstance(files, list) or not files:
        raise ValidationError("file list is empty")
    seen, out = set(), []
    for f in files:
        if not isinstance(f, dict) or "name" not in f or "size" not in f:
            raise ValidationError("each file needs 'name' and 'size'")
        name = str(f["name"]).strip()
        if not name or name in seen:
            raise ValidationError(f"blank or duplicate file name {name!r}")
        seen.add(name)
        out.append({"name": name, "size": validate_int(f["size"], f"{name} size", lo=1)})
    return total, sorted(used), out
