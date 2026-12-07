"""Fail-closed, bounded APT index acquisition for the pinned P2-006 QA snapshot.

This helper only chooses an isolated, freshly downloaded signed-index directory.
It never installs packages, changes the snapshot/pins, or accepts live apt indexes.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

SNAPSHOT_RE = re.compile(r"^\d{8}T\d{6}Z$")
SUITES = ("noble", "noble-updates", "noble-security")
RETRY_DELAYS = (2, 5)
COMPONENTS = ("main", "universe")
INDEX_SUFFIXES = ("", ".lz4", ".gz", ".xz", ".bz2")
INDEX_SUMMARY = "E: Some index files failed to download. They have been ignored, or old ones used instead."
BAD_SECURITY_MARKERS = (
    "NO_PUBKEY", "BADSIG", "EXPKEYSIG", "REVKEYSIG", "Hash Sum mismatch",
    "is not signed", "does not have a Release file", "Clearsigned file isn't valid",
    "signatures couldn't be verified", "Signature verification failed",
    "GPG error:", "File has unexpected size", "Certificate verification failed",
)


class SnapshotIndexError(RuntimeError):
    """APT index acquisition failed without any allowed fallback."""



class _AcquisitionDiagnostics:
    """Numeric/enum-only stderr observations; never commands, output or environment."""
    def __init__(self, clock, helper, gnu_timeout=False):
        self.clock, self.helper, self.gnu_timeout = clock, helper, gnu_timeout
        self.started = clock()
        self.deadline = None
        self.stage, self.attempt, self.limit = "validation", 0, None
        self.command_elapsed = None
        self.classification = "NOT_EVALUATED"

    def emit(self, event, disposition, *, returncode=None, python_timeout=False,
             error_type=None, now=None):
        now = self.clock() if now is None else now
        indicator = "NOT_APPLICABLE" if not self.gnu_timeout else "NOT_OBSERVED"
        if self.gnu_timeout and returncode in (124, 137):
            indicator = "EXIT_124_TIMEOUT_STATUS" if returncode == 124 else "EXIT_137_KILL_INDICATOR"
        record = {
            "schema": 1, "helper": self.helper, "stage": self.stage,
            "attempt": self.attempt, "event": event, "disposition": disposition,
            "elapsed_seconds": round(now - self.started, 6),
            "command_elapsed_seconds": self.command_elapsed,
            "effective_attempt_limit_seconds": self.limit,
            "term_deadline_seconds": self.limit - 5 if self.gnu_timeout and self.limit else None,
            "kill_grace_seconds": 5 if self.gnu_timeout else None,
            "transport_timeout_seconds": 30,
            "remaining_acquisition_budget_seconds": round(self.deadline - now, 6)
                if self.deadline is not None else None,
            "installation_outside_acquisition_budget": self.stage == "offline_install",
            "wrapper_returncode": returncode, "native_apt_exit_code": "NOT_OBSERVED",
            "gnu_timeout_indicator": indicator,
            "wrapper_signal": -returncode if returncode is not None and returncode < 0 else None,
            "shell_signal_indicator": returncode - 128 if returncode in (137, 143) else None,
            "python_timeout_expired": python_timeout, "exception_type": error_type,
            "retry_classification": self.classification,
        }
        print("P2-006_ACQUISITION_DIAGNOSTIC " + json.dumps(record, sort_keys=True),
              file=sys.stderr, flush=True)

    def invoke(self, runner, args, **kwargs):
        self.limit = kwargs.get("timeout")
        self.command_elapsed = None
        start = self.clock()
        self.emit("command_start", "RUNNING", now=start)
        try:
            result = runner(args, **kwargs)
        except Exception as exc:
            end = self.clock()
            self.command_elapsed = round(end - start, 6)
            self.emit("command_end", "EXCEPTION", now=end,
                      python_timeout=isinstance(exc, subprocess.TimeoutExpired),
                      error_type=type(exc).__name__)
            raise
        end = self.clock()
        self.command_elapsed = round(end - start, 6)
        self.emit("command_end", "RETURNED", returncode=result.returncode, now=end)
        return result


def _python_exit(helper, code, started):
    print("P2-006_ACQUISITION_DIAGNOSTIC " + json.dumps({
        "schema": 1, "helper": helper, "stage": "python_wrapper", "event": "exit",
        "python_wrapper_exit_code": code, "native_apt_exit_code": "NOT_OBSERVED",
        "elapsed_seconds": round(time.monotonic() - started, 6),
    }, sort_keys=True), file=sys.stderr, flush=True)


def _inrelease_path(lists: Path, snapshot: str, suite: str) -> Path:
    return lists / f"snapshot.ubuntu.com_ubuntu_{snapshot}_dists_{suite}_InRelease"


def _transient_only(diagnostics: str, snapshot: str) -> bool:
    """Retry only named index targets on the exact official pin, never packages."""
    if any(marker.lower() in diagnostics.lower() for marker in BAD_SECURITY_MARKERS):
        return False
    expected = re.compile(
        r"^(?:W|E): Failed to fetch https://snapshot\.ubuntu\.com/ubuntu/"
        + re.escape(snapshot)
        + r"/dists/(?:noble|noble-updates|noble-security)/"
        + r"(?:InRelease|(?:main|universe)/(?:binary-(?:amd64|all)/Packages"
        + r"|i18n/Translation-en|cnf/Commands-amd64)(?:\.(?:gz|xz|bz2|lz4))?)"
        + r"\s+(?:500|502|503)\b"
    )
    failed_fetch = [line.strip() for line in diagnostics.splitlines()
                    if "Failed to fetch" in line]
    if not failed_fetch or not all(expected.search(line) for line in failed_fetch):
        return False
    # Do not retry a mixed permanent or unknown APT error, even when a 503 exists.
    for line in diagnostics.splitlines():
        if line.startswith("E:") and "Failed to fetch" not in line and line.strip() != INDEX_SUMMARY:
            return False
    return True


def _complete_indexes(lists: Path, snapshot: str) -> bool:
    """APT must authenticate a fresh complete set, including required Packages."""
    def present(path: Path) -> bool:
        return not path.is_symlink() and path.is_file() and path.stat().st_size > 0

    return all(
        present(_inrelease_path(lists, snapshot, suite))
        and all(any(present(lists / (
            f"snapshot.ubuntu.com_ubuntu_{snapshot}_dists_{suite}_{component}"
            f"_binary-amd64_Packages{suffix}"
        )) for suffix in INDEX_SUFFIXES) for component in COMPONENTS)
        for suite in SUITES
    )


def update_snapshot_indexes(
    qa_apt: Path, snapshot: str, *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Path:
    """Return only a complete fresh index set; diagnostics use stderr only."""
    observer = _AcquisitionDiagnostics(clock, "index")
    try:
        result = _update_snapshot_indexes(qa_apt, snapshot, runner=runner,
                                          sleeper=sleeper, observer=observer)
    except Exception as exc:
        observer.emit("helper_end", "FAIL_CLOSED", error_type=type(exc).__name__)
        raise
    observer.emit("helper_end", "COMPLETED")
    return result


def _update_snapshot_indexes(qa_apt, snapshot, *, runner, sleeper, observer):
    """Original acquisition/retry policy; observer never supplies policy inputs."""
    if not SNAPSHOT_RE.fullmatch(snapshot):
        raise SnapshotIndexError("Invalid pinned Ubuntu snapshot identifier")
    if not qa_apt.is_dir() or not (qa_apt / "sources.list").is_file():
        raise SnapshotIndexError("Isolated pinned sources.list is missing")

    for attempt in range(1, len(RETRY_DELAYS) + 2):
        observer.stage, observer.attempt = "index", attempt
        observer.classification = "NOT_EVALUATED"
        lists = qa_apt / f"lists-{attempt}"
        lists.mkdir(mode=0o755)
        (lists / "partial").mkdir(mode=0o755)
        lists.chmod(0o755)
        (lists / "partial").chmod(0o755)
        args = [
            "sudo", "apt-get",
            "-o", f"Dir::Etc::sourcelist={qa_apt / 'sources.list'}",
            "-o", "Dir::Etc::sourceparts=-",
            "-o", f"Dir::State::lists={lists}",
            "-o", "Acquire::Check-Valid-Until=false",
            "-o", "APT::Update::Error-Mode=any",
            "-o", "Acquire::Retries=0",
            "-o", "Acquire::http::Timeout=30",
            "-o", "Acquire::https::Timeout=30",
            "update", "-qq",
        ]
        result = observer.invoke(runner, args, text=True, capture_output=True, check=False)
        diagnostics = (result.stdout or "") + "\n" + (result.stderr or "")
        print(f"[P2-006 pinned index attempt {attempt}/{len(RETRY_DELAYS)+1}]", file=sys.stderr)
        if diagnostics.strip():
            print(diagnostics.rstrip(), file=sys.stderr)
        complete = _complete_indexes(lists, snapshot)
        has_fetch_errors = "Failed to fetch" in diagnostics
        # InRelease files alone do not prove every component index was acquired.
        # Never accept APT's partial/stale-index summary, even with exit status 0.
        has_partial_index_summary = "some index files failed to download" in diagnostics.lower()
        has_integrity_error = any(marker.lower() in diagnostics.lower()
                                  for marker in BAD_SECURITY_MARKERS)
        has_other_error = any(line.startswith("E:") and "Failed to fetch" not in line and line.strip() != INDEX_SUMMARY
                              for line in diagnostics.splitlines())
        if result.returncode == 0 and complete and not (
            has_fetch_errors or has_partial_index_summary or has_integrity_error or has_other_error
        ):
            observer.classification = "SUCCESS_COMPLETE_SIGNED_INDEXES"
            observer.emit("decision", "ACCEPTED", returncode=result.returncode)
            return lists
        retryable = _transient_only(diagnostics, snapshot)
        observer.classification = "TRANSIENT_ONLY" if retryable else "NON_TRANSIENT_OR_MIXED"
        observer.emit("decision", "FAIL_CLOSED" if not retryable else
                      "RETRY_EXHAUSTED" if attempt > len(RETRY_DELAYS) else "RETRY",
                      returncode=result.returncode)
        if not retryable:
            raise SnapshotIndexError(
                f"Pinned snapshot index acquisition failed closed at attempt {attempt}; "
                f"apt_exit={result.returncode}, complete={complete}, retryable=false"
            )
        if attempt > len(RETRY_DELAYS):
            raise SnapshotIndexError("Pinned snapshot index acquisition exhausted 3 attempts (HTTP 500/502/503)")
        delay = RETRY_DELAYS[attempt - 1]
        print(f"[P2-006 pinned index retry after {delay}s; fresh lists required]", file=sys.stderr)
        sleeper(delay)
    raise AssertionError("Unreachable index retry state")


def main() -> int:
    started = time.monotonic()
    if len(sys.argv) != 3:
        print("usage: p2_006_snapshot_index.py <isolated-apt-dir> <pinned-snapshot>", file=sys.stderr)
        _python_exit("index", 2, started)
        return 2
    try:
        verified_lists = update_snapshot_indexes(Path(sys.argv[1]), sys.argv[2])
    except (SnapshotIndexError, OSError, subprocess.TimeoutExpired) as exc:
        detail = "Python subprocess.TimeoutExpired (command withheld)" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        print(f"P2-006 pinned index FAILURE: {detail}", file=sys.stderr)
        _python_exit("index", 1, started)
        return 1
    print(verified_lists)
    _python_exit("index", 0, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
