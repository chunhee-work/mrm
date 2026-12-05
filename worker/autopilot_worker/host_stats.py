"""What the machine under the worker is doing: CPU, GPU, memory, and how many cases the worker may run at once.

Written into worker_runtimes.host_stats next to the heartbeat, for the admin Workflow page (owner 2026-12-05). Read-only
look at the host with the system's own tools (ps, vm_stat, sysctl, ioreg on macOS; /proc on Linux): no new dependency, no
sudo. It must never get in the worker's way: every probe has a short timeout, a failed probe is a missing number, and
report() swallows every error (one log line a minute at most)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

EVERY = 15.0  # seconds between two looks at the host, however often the heartbeat runs
_lock = threading.Lock()
_last: dict = {"t": -1e9, "stats": None, "miss": -1e9}
_static: dict = {}


def _run(argv: list[str], timeout: float = 2.0) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False).stdout
    except Exception:
        return ""


def parse_ps_cpu(out: str, cores: int) -> float | None:
    """`ps -A -o %cpu=`: one number per process, each a share of ONE core. The host's load = their sum over all cores."""
    vals = []
    for line in out.split():
        try:
            vals.append(float(line.replace(",", ".")))
        except ValueError:
            pass
    if not vals:
        return None
    return round(max(0.0, min(100.0, sum(vals) / max(1, cores))), 1)


def parse_loadavg(out: str, cores: int) -> float | None:
    """Linux /proc/loadavg: the 1-minute load over the core count, as a percent (ps %cpu on Linux is a lifetime average, not now)."""
    try:
        return round(max(0.0, min(100.0, float(out.split()[0]) / max(1, cores) * 100)), 1)
    except (ValueError, IndexError):
        return None


def parse_ioreg_gpu(out: str) -> float | None:
    """macOS `ioreg -r -d 1 -w 0 -c IOAccelerator`: "Device Utilization %"=37 inside PerformanceStatistics."""
    hits = [int(m) for m in re.findall(r'"Device Utilization %"\s*=\s*(\d+)', out)]
    return float(max(0, min(100, max(hits)))) if hits else None


def parse_vm_stat(out: str) -> float | None:
    """macOS `vm_stat`: memory in use = (active + wired + compressed pages) x page size, in GB."""
    size = re.search(r"page size of (\d+) bytes", out)
    pages = 0
    found = False
    for key in ("Pages active", "Pages wired down", "Pages occupied by compressor"):
        m = re.search(rf"{key}:\s+(\d+)", out)
        if m:
            pages += int(m.group(1))
            found = True
    if not size or not found:
        return None
    return round(pages * int(size.group(1)) / 2**30, 1)


def parse_meminfo(out: str) -> tuple[float | None, float | None]:
    """Linux /proc/meminfo -> (used GB, total GB)."""
    total = re.search(r"MemTotal:\s+(\d+) kB", out)
    free = re.search(r"MemAvailable:\s+(\d+) kB", out)
    if not total or not free:
        return None, None
    t = int(total.group(1)) / 2**20
    return round(t - int(free.group(1)) / 2**20, 1), round(t, 1)


def disk_gb(path: str | None = None, usage=shutil.disk_usage) -> tuple[float | None, float | None]:
    """Storage of the disk the worker lives on -> (used GB, total GB). Used = total - free: on macOS the home folder's volume
    shares one pool with the system volume, so "used" of that volume alone would leave the system out."""
    try:
        u = usage(path or os.path.expanduser("~"))
        return round((u.total - u.free) / 2**30, 1), round(u.total / 2**30, 1)
    except Exception:
        return None, None


def _host() -> dict:
    """Chip name and memory size: asked once."""
    if not _static:
        cores = os.cpu_count() or 1
        chip, total = "", None
        if sys.platform == "darwin":
            chip = _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
            try:
                total = round(int(_run(["sysctl", "-n", "hw.memsize"]).strip()) / 2**30, 1)
            except ValueError:
                total = None
        _static.update(cores=cores, chip=chip[:60], mem_total_gb=total)
    return _static


def sample(slots: int) -> dict:
    """One look at the host. Any number it could not read is None."""
    host = _host()
    cores = host["cores"]
    stats = {"at": int(time.time()), "cpu": None, "gpu": None,
             "mem_used_gb": None, "mem_total_gb": host["mem_total_gb"], "cores": cores, "chip": host["chip"], "slots": int(slots),
             "disk_used_gb": None, "disk_total_gb": None}
    stats["disk_used_gb"], stats["disk_total_gb"] = disk_gb()
    if sys.platform == "darwin":
        stats["cpu"] = parse_ps_cpu(_run(["ps", "-A", "-o", "%cpu="]), cores)
        stats["gpu"] = parse_ioreg_gpu(_run(["ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"]))
        stats["mem_used_gb"] = parse_vm_stat(_run(["vm_stat"]))
    else:
        try:
            with open("/proc/loadavg", encoding="utf-8") as f:
                stats["cpu"] = parse_loadavg(f.read(), cores)
            with open("/proc/meminfo", encoding="utf-8") as f:
                stats["mem_used_gb"], stats["mem_total_gb"] = parse_meminfo(f.read())
        except OSError:
            pass
    return stats


def report(repo, worker_id: str, slots: int | None = None, *, now=time.monotonic) -> None:
    """Called next to every heartbeat; looks at the host at most every EVERY seconds. Never raises.
    slots=None (the lease thread, which does not know the config): the slot count of the last full call."""
    try:
        with _lock:  # only to decide WHO looks: the look itself (up to a few seconds of probes) runs outside, so no heartbeat waits for it
            if slots is not None:
                _last["slots"] = int(slots)
            if now() - _last["t"] < EVERY:
                return
            _last["t"] = now()
            n = _last.get("slots", 1)
        repo.host_stats(worker_id, json.dumps(sample(n)))
    except Exception as e:  # a dashboard number is never worth a failed pass
        if now() - _last["miss"] >= 60:
            _last["miss"] = now()
            print(f"host stats skipped: {type(e).__name__}: {str(e)[:160]}", file=sys.stderr, flush=True)
