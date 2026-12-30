"""`ghost daily-stats`: save the stats to their own branch on GitHub every morning.

The numbers need the YouTube sign-in, which only exists on the Mac, so the Mac reads them and
pushes them. Anything that can read the repo can then follow them, without the sign-in.

They go on a branch of their own, which shares no history with main, so the daily commits
never show up in main's history or in pull requests. Only the files listed in `_files` are
ever committed there, and they are written straight into git: the working folder, the
checked-out branch and anything not committed in it are left alone.
"""

import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Config, GhostError
from .store import Store

BRANCH = "stats"
REMOTE = "origin"
LABEL = "com.ghostcontroller.stats"
DEFAULT_TIME = "10:00"
# launchd starts jobs with a bare PATH; git and its sign-in helpers (gh, for one) may be in Homebrew.
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

BRANCH_README = """# Ghost Controller stats

`ghost daily-stats` on the Mac adds a commit here every morning. This branch shares no history
with main. The format of each file is described in the README on main, under "Save the stats every day".

- `status.json`: whether the last run worked, and when it ran
- `latest.json`, `latest.txt`: the numbers from the last run that worked
- `days/YYYY-MM-DD.json`, `days/YYYY-MM-DD.txt`: the numbers from each day, by the day on the Mac
"""


def run(cfg: Config, store: Store, now: datetime | None = None, dry_run: bool = False) -> int:
    """Read the stats without a browser and push them to the stats branch. Returns the exit code."""
    from . import cli  # cli imports this module

    now = now or datetime.now(timezone.utc)
    day = now.astimezone(ZoneInfo(cfg.timezone)).date()
    error = None
    try:
        stats = cli.gather_stats(cfg, store, None, None, browser=False, now=now)
        text, data = cli.full_stats_text(cfg, stats), cli.stats_data(cfg, stats, now)
    except GhostError as e:
        error = str(e)
    except Exception as e:  # anything else still gets recorded, so a missed day is explained
        error = f"{type(e).__name__}: {e}"
    status = {"format": 1, "ok": error is None, "ran_at": cli._utc(now), "day": day.isoformat(), "error": error}
    if dry_run:
        print(text if error is None else f"Error: {error}")
        return 0 if error is None else 1
    files = {"README.md": BRANCH_README, "status.json": _json(status)}
    if error is None:
        files |= {"latest.json": _json(data), "latest.txt": text + "\n"}
        files |= {f"days/{day}.json": _json(data), f"days/{day}.txt": text + "\n"}
    message = f"Stats for {day:%b %d %Y}" if error is None else f"Stats for {day:%b %d %Y} failed"
    commit = save_to_branch(cfg.root, files, message)
    pushed = push(cfg.root)
    if error:
        print(f"Error: {error}", file=sys.stderr)
    else:
        print(text)
    where = f"the {BRANCH} branch" if pushed else f"the {BRANCH} branch on this Mac only, as the push failed"
    print(f"\nSaved to {where} ({commit[:7]}).")
    return 0 if error is None and pushed else 1


def save_to_branch(repo: Path, files: dict[str, str], message: str, branch: str = BRANCH) -> str:
    """Commit these files onto branch, keeping the files already there. Returns the new commit."""
    root = Path(_git(repo, "rev-parse", "--show-toplevel"))
    if _git(root, "symbolic-ref", "-q", "HEAD", check=False) == f"refs/heads/{branch}":
        raise GhostError(f"The {branch} branch is checked out here. Switch back to main with: git switch main")
    # Offline, this still commits on this Mac, and the next run that can reach GitHub pushes it.
    if _git(root, "ls-remote", "--heads", REMOTE, branch, check=False):
        _git(root, "fetch", "--quiet", REMOTE, f"+refs/heads/{branch}:refs/remotes/{REMOTE}/{branch}", check=False)
    local = _rev(root, f"refs/heads/{branch}")
    remote = _rev(root, f"refs/remotes/{REMOTE}/{branch}")
    # Build on this Mac's copy only if it has everything GitHub has, e.g. after a push failed.
    parent = local if local and (not remote or _is_ancestor(root, remote, local)) else remote
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _git(root, "read-tree", *([parent] if parent else ["--empty"]), env=env)
        for name, content in files.items():
            blob = _git(root, "hash-object", "-w", "--stdin", input=content)
            _git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}", env=env)
        tree = _git(root, "write-tree", env=env)
    commit = _git(root, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", message, env=_identity(root))
    _git(root, "update-ref", f"refs/heads/{branch}", commit, *([local] if local else []))
    return commit


def push(repo: Path, branch: str = BRANCH) -> bool:
    try:
        _git(repo, "push", "--quiet", REMOTE, f"refs/heads/{branch}:refs/heads/{branch}")
        return True
    except GhostError as e:
        print(e, file=sys.stderr)
        return False


def plist(config_file: Path, at: str = DEFAULT_TIME, python: str | None = None) -> dict:
    """The launch agent. It runs at the time given, or when the Mac next wakes if it was asleep then."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", at)
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise GhostError(f'--at should be a time like "10:00", not {at!r}.')
    config_file = config_file.expanduser().resolve()
    log = str(Path.home() / "Library" / "Logs" / "ghostcontroller-stats.log")
    return {
        "Label": LABEL,
        # This Python, so the job uses the same .venv as the command that set it up.
        "ProgramArguments": [python or sys.executable, "-m", "ghostcontroller.cli", "--config", str(config_file), "daily-stats"],
        "WorkingDirectory": str(config_file.parent),
        "StartCalendarInterval": {"Hour": int(m[1]), "Minute": int(m[2])},
        "EnvironmentVariables": {"PATH": PATH},
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def agent_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def install(config_file: Path, at: str = DEFAULT_TIME) -> None:
    job = plist(config_file, at)
    path = agent_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}", check=False)  # an older copy, if any
    path.write_bytes(plistlib.dumps(job))
    _launchctl("bootstrap", f"gui/{os.getuid()}", str(path))
    hour, minute = job["StartCalendarInterval"]["Hour"], job["StartCalendarInterval"]["Minute"]
    print(f"The stats will be saved every day at {hour}:{minute:02d}, or when the Mac next wakes.")
    print(f"Its output goes to {job['StandardOutPath']}.")
    print(f"Run it now with: launchctl kickstart gui/{os.getuid()}/{LABEL}")


def remove() -> None:
    _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}", check=False)
    path = agent_file()
    if path.exists():
        path.unlink()
        print("The daily stats are turned off.")
    else:
        print("The daily stats weren't set up on this Mac.")


def _launchctl(*args: str, check: bool = True) -> None:
    try:
        r = subprocess.run(["launchctl", *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise GhostError("launchctl isn't here. The daily stats can only be set up on a Mac.") from None
    if check and r.returncode:
        raise GhostError(f"launchctl {args[0]} failed: {(r.stderr or r.stdout).strip()}")


def _json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _identity(repo: Path) -> dict:
    """Commit as the person set up in git, or as the job if git has no name or email set."""
    env = {}
    if not _git(repo, "config", "user.name", check=False):
        env |= {"GIT_AUTHOR_NAME": "ghost daily-stats", "GIT_COMMITTER_NAME": "ghost daily-stats"}
    if not _git(repo, "config", "user.email", check=False):
        env |= {"GIT_AUTHOR_EMAIL": "ghost-stats@localhost", "GIT_COMMITTER_EMAIL": "ghost-stats@localhost"}
    return env


def _rev(repo: Path, ref: str) -> str:
    return _git(repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", check=False)


def _is_ancestor(repo: Path, a: str, b: str) -> bool:
    return subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", a, b], capture_output=True).returncode == 0


def _git(repo: Path, *args: str, check: bool = True, input: str | None = None, env: dict | None = None) -> str:
    try:
        r = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            encoding="utf-8",  # launchd may start the job with no language set, and titles aren't all ASCII
            input=input,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})},  # never wait for a password nobody sees
        )
    except FileNotFoundError:
        raise GhostError("git isn't installed. Install it with: xcode-select --install") from None
    if check and r.returncode:
        raise GhostError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""
