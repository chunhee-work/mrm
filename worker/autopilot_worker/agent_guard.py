"""PreToolUse hook for the worker's Claude Code runs (agent.py): blocks a Bash command that would print a Merimen session, a key,
a password or the environment, or that logs in to Merimen. Exit 2 = blocked (Claude Code shows the reason to the agent)."""
from __future__ import annotations  # review r19: run by the Mac's Python 3.9 as a hook; `str | None` would crash it (exit 1 = not blocked)

import json
import re
import sys

BLOCK = [
    (re.compile(r"session_\w*\.txt|session_base", re.I), "reads a Merimen session"),
    (re.compile(r"\.config/gh\b|hosts\.yml", re.I), "reads the GitHub login"),
    (re.compile(r"\b(relogin\w*|login)\.mjs\b", re.I), "logs in to Merimen (only the worker's own login does that)"),
    (re.compile(r"dsp_docmanage|act_docinfo|dsp_getfile", re.I), "opens a Merimen URL that logs the session out"),
    (re.compile(r"(^|[;&|(`]\s*)(printenv|env|set|export\s+-p|declare\s+-x)\s*($|[;&|)`>])"), "prints the environment"),
    (re.compile(r"\$\{?\w*(KEY|TOKEN|SECRET|PASS\w*|CRED\w*|COOKIE)\w*\}?", re.I), "prints a key or password variable"),
    (re.compile(r"\.env\b|/proc/\S*/environ|credentials?\.json|\.netrc|\.git-credentials", re.I), "reads a file of keys"),
    (re.compile(r"\b(cookies?|storageState|localStorage)\b.*\b(print|dump|echo|cat|console\.log)\b|\b(print|dump|echo|cat|console\.log)\b.*\bcookies?\b", re.I),
     "prints browser cookies"),
]


def why(command: str) -> str | None:
    for rx, what in BLOCK:
        if rx.search(command or ""):
            return what
    return None


def main() -> int:
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return 0
    c = ((ev.get("tool_input") or {}).get("command")) or ""
    w = why(c)
    if w:
        print(f"Blocked on the worker: this command {w}.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
