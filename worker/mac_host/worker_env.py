"""Cutover helper (design.md Rollout 3.5, 3.6, 3.8): carry the nohup worker's environment into /etc/mrm-worker.env for systemd,
and check what the systemd worker really got. Run with sudo and the system python3. It prints key names only, never a value.

  save  <pid> <saved>                 copy /proc/<pid>/environ (NUL separated, as it is) to <saved>, mode 600
  build <saved> <out> KEY=VALUE ...   write <out> (mode 600): every saved key except DROP and the keys given, then the keys given;
                                      every value in double quotes with \\ " ` $ escaped, which systemd's EnvironmentFile reads back
                                      as the same bytes. Stops (exit 2) on PGTZ or a value with a line break.
  check <saved> <pid> KEY ...         compare a running process's environment with <saved>: passes (exit 0) when the only keys that
                                      are missing are DROP, and the only keys that are new or changed are the keys named, or ones
                                      systemd sets itself (SYSTEMD_SET, and SYSTEMD_NEW when the
                                      nohup worker did not have them). Otherwise prints the other key names and exits 1.
"""
from __future__ import annotations

import os
import sys

DROP = {"PWD", "SHLVL", "_", "OLDPWD"}  # the old shell's own keys
SYSTEMD_SET = {"INVOCATION_ID", "JOURNAL_STREAM", "SYSTEMD_EXEC_PID", "MANAGERPID", "NOTIFY_SOCKET", "WATCHDOG_PID",
               "WATCHDOG_USEC", "LISTEN_PID", "LISTEN_FDS", "LISTEN_FDNAMES", "MEMORY_PRESSURE_WATCH",
               "MEMORY_PRESSURE_WRITE", "CREDENTIALS_DIRECTORY", "RUNTIME_DIRECTORY", "STATE_DIRECTORY", "CACHE_DIRECTORY",
               "LOGS_DIRECTORY", "CONFIGURATION_DIRECTORY"}
SYSTEMD_NEW = {"USER", "LOGNAME", "HOME", "SHELL", "LANG"}  # set by systemd for User= (and locale.conf); allowed only when new


def parse(raw: bytes) -> dict[str, str]:
    env = {}
    for item in raw.split(b"\0"):
        if b"=" in item:
            k, v = item.split(b"=", 1)
            env[k.decode()] = v.decode("utf-8", "surrogateescape")
    return env


def quote(v: str) -> str:
    out = v
    for c in ("\\", '"', "`", "$"):
        out = out.replace(c, "\\" + c)
    return f'"{out}"'


def _write600(path: str, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(path, 0o600)


def save(pid: str, saved: str) -> int:
    with open(f"/proc/{int(pid)}/environ", "rb") as f:
        raw = f.read()
    _write600(saved, raw)
    print(f"Saved {len(parse(raw))} keys")
    return 0


def build(saved: str, out: str, extra: list[str]) -> int:
    env = parse(open(saved, "rb").read())
    if "PGTZ" in env:
        print("STOP: the saved environment sets PGTZ (Design 6 c2 needs the database's default time zone)")
        return 2
    new = dict(e.split("=", 1) for e in extra)
    keep = {k: v for k, v in env.items() if k not in DROP and k not in new}
    bad = sorted(k for k, v in {**keep, **new}.items() if "\n" in v or "\r" in v)
    if bad:
        print("STOP: a value has a line break: " + ", ".join(bad))
        return 2
    lines = [f"{k}={quote(v)}" for k, v in sorted(keep.items())] + [f"{k}={quote(v)}" for k, v in new.items()]
    _write600(out, ("\n".join(lines) + "\n").encode("utf-8", "surrogateescape"))
    print(f"Written {len(lines)} keys ({len(new)} new: {', '.join(new)})")
    return 0


def compare(before: dict[str, str], after: dict[str, str], named: set[str]) -> list[str]:
    """The key names that break the rule in the module docstring, each with what happened to it."""
    bad = [f"missing {k}" for k in sorted(before) if k not in after and k not in DROP and k not in named]
    for k in sorted(after):
        if k in named or k in SYSTEMD_SET:
            continue
        if k not in before:
            if k not in SYSTEMD_NEW:
                bad.append(f"new {k}")
        elif after[k] != before[k]:
            bad.append(f"changed {k}")
    return bad


def check(saved: str, pid: str, named: list[str]) -> int:
    before = parse(open(saved, "rb").read())
    with open(f"/proc/{int(pid)}/environ", "rb") as f:
        after = parse(f.read())
    bad = compare(before, after, set(named))
    missing_named = [k for k in named if k not in after]
    if bad or missing_named:
        print("FAIL: " + ", ".join(bad + [f"not set {k}" for k in missing_named]))
        return 1
    print("OK: only " + ", ".join(named) + " and systemd's own keys differ")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "save":
        return save(argv[1], argv[2])
    if len(argv) >= 3 and argv[0] == "build":
        return build(argv[1], argv[2], argv[3:])
    if len(argv) >= 3 and argv[0] == "check":
        return check(argv[1], argv[2], argv[3:])
    print(__doc__)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
