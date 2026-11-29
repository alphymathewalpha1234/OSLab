"""Python-to-Bash bridge. Scripts live in scripts/ and are run with a timeout."""
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


class BashError(Exception):
    """Raised when a Bash helper is missing, fails or times out."""


def run_script(name, *args, timeout=10):
    script = SCRIPTS / name
    if not script.exists():
        raise BashError(f"script not found: {name}")
    try:
        proc = subprocess.run(["bash", str(script), *map(str, args)],
                              capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise BashError("bash is not available on this system")
    except subprocess.TimeoutExpired:
        raise BashError(f"{name} timed out after {timeout}s")
    if proc.returncode != 0:
        raise BashError(f"{name} failed (exit {proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout.strip()


def system_info():
    return run_script("sysinfo.sh")


def log_summary(log_path=None):
    return run_script("log_summary.sh", *( [log_path] if log_path else [] ))
