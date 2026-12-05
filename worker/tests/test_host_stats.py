"""The host numbers the worker writes next to its heartbeat (admin Workflow page): parsing, the 15 s pause, and that a
failure never reaches the worker's pass."""
import json

from autopilot_worker import host_stats as hs


def test_cpu_is_the_sum_of_all_processes_over_all_cores():
    assert hs.parse_ps_cpu(" 12.5\n  0.0\n 87.5\n", 4) == 25.0
    assert hs.parse_ps_cpu("400.0\n400.0\n", 4) == 100.0  # never above 100
    assert hs.parse_ps_cpu("12,5\n", 1) == 12.5  # a comma locale
    assert hs.parse_ps_cpu("", 8) is None


def test_gpu_from_ioreg():
    out = '| "PerformanceStatistics" = {"In use system memory"=123,"Device Utilization %"=37,"Renderer Utilization %"=30}'
    assert hs.parse_ioreg_gpu(out) == 37.0
    assert hs.parse_ioreg_gpu("no accelerator here") is None


def test_memory_from_vm_stat():
    out = ("Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 1000.\nPages active: 131072.\n"
           "Pages wired down: 65536.\nPages occupied by compressor: 65536.\n")
    assert hs.parse_vm_stat(out) == 4.0  # 262144 pages x 16 KiB
    assert hs.parse_vm_stat("garbage") is None


def test_memory_from_proc_meminfo():
    assert hs.parse_meminfo("MemTotal:       16777216 kB\nMemAvailable:    4194304 kB\n") == (12.0, 16.0)
    assert hs.parse_meminfo("") == (None, None)


class Repo:
    def __init__(self): self.rows = []
    def host_stats(self, worker_id, stats_json): self.rows.append((worker_id, json.loads(stats_json)))


def _fresh(monkeypatch):
    monkeypatch.setattr(hs, "_last", {"t": -1e9, "stats": None, "miss": -1e9})
    monkeypatch.setattr(hs, "sample", lambda slots: {"cpu": 5.0, "slots": slots})


def test_report_writes_once_per_pause_and_keeps_the_slot_count(monkeypatch):
    _fresh(monkeypatch)
    repo, t = Repo(), [100.0]
    hs.report(repo, "w1", 6, now=lambda: t[0])
    hs.report(repo, "w1", 6, now=lambda: t[0])  # the same moment: no second look at the host
    assert repo.rows == [("w1", {"cpu": 5.0, "slots": 6})]
    t[0] += hs.EVERY + 1
    hs.report(repo, "w1", now=lambda: t[0])  # the lease thread does not know the slots: the last known count stands
    assert repo.rows[-1] == ("w1", {"cpu": 5.0, "slots": 6}) and len(repo.rows) == 2


def test_report_never_raises(monkeypatch, capsys):
    _fresh(monkeypatch)

    class Broken:
        def host_stats(self, *a): raise RuntimeError("column host_stats does not exist")

    hs.report(Broken(), "w1", 1, now=lambda: 0.0)
    hs.report(object(), "w1", 1, now=lambda: 30.0)  # a repo without the method (older fakes)
    err = capsys.readouterr().err
    assert err.count("host stats skipped") == 1  # one line a minute at most


def test_a_real_sample_has_every_key():
    s = hs.sample(3)
    assert set(s) == {"at", "cpu", "gpu", "mem_used_gb", "mem_total_gb", "cores", "chip", "slots", "disk_used_gb", "disk_total_gb"} and s["slots"] == 3


def test_cpu_on_linux_from_the_load_average():
    assert hs.parse_loadavg("2.00 1.50 1.00 3/456 789\n", 4) == 50.0
    assert hs.parse_loadavg("64.0 1 1 1/1 1\n", 4) == 100.0
    assert hs.parse_loadavg("", 4) is None


def test_a_missing_system_tool_is_a_missing_number_not_an_error(monkeypatch):
    assert hs._run(["no-such-binary-anywhere-xyz"]) == ""  # the tool is not installed
    monkeypatch.setattr(hs, "_run", lambda *a, **k: "")
    monkeypatch.setattr(hs.sys, "platform", "darwin")
    monkeypatch.setattr(hs, "_static", {})
    s = hs.sample(2)
    assert s["cpu"] is None and s["gpu"] is None and s["mem_used_gb"] is None and s["slots"] == 2


def test_a_slow_look_at_the_host_does_not_hold_the_other_heartbeat(monkeypatch):
    """The lease thread and the main loop both call report(). While one is probing the host, the other must return at once."""
    import threading
    monkeypatch.setattr(hs, "_last", {"t": -1e9, "stats": None, "miss": -1e9})
    started, release = threading.Event(), threading.Event()

    def slow(slots):
        started.set()
        release.wait(5)
        return {"cpu": 1.0, "slots": slots}

    monkeypatch.setattr(hs, "sample", slow)
    repo = Repo()
    first = threading.Thread(target=hs.report, args=(repo, "w1", 2), kwargs={"now": lambda: 100.0})
    first.start()
    assert started.wait(2)
    second = threading.Thread(target=hs.report, args=(repo, "w1", 2), kwargs={"now": lambda: 101.0})
    second.start()
    second.join(1)
    blocked = second.is_alive()
    release.set()
    first.join(5)
    second.join(5)
    assert not blocked and len(repo.rows) == 1


def test_storage_is_total_minus_free():
    class U:
        total, used, free = 256 * 2**30, 20 * 2**30, 100 * 2**30  # macOS: "used" of one volume leaves the system volume out
    assert hs.disk_gb("/x", usage=lambda p: U) == (156.0, 256.0)

    def boom(p):
        raise OSError("gone")
    assert hs.disk_gb("/x", usage=boom) == (None, None)
