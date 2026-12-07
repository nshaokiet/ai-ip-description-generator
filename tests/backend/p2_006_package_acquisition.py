"""CI-only APT package stage v1.1.0: native resolver/download, verified cache, offline install."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
from urllib.parse import unquote, urlsplit

SNAPSHOT = "20261009T000000Z"
BACKOFF = (2, 5)
BUDGET_SECONDS = 480
ATTEMPT_SECONDS = 300
INSTALL_SECONDS = 120
CI_JOB_SECONDS = 2400
DOWNSTREAM_RESERVE_SECONDS = 400
CI_SAFETY_SECONDS = 60
SUMMARY = "E: Unable to fetch some archives, maybe run apt-get update or try with --fix-missing?"


class AcquisitionError(RuntimeError):
    pass


class _CIJobBudget:
    """Kernel-derived job clock; local acquisition keeps its existing independent clock."""
    def __init__(self, started, clock, job_seconds=CI_JOB_SECONDS):
        self.job_seconds = job_seconds
        self.started, self.clock, self.last = started, clock, started
        self.remaining()  # Reject future/nonfinite origins before invoking APT.

    def remaining(self):
        now = self.clock()
        if not math.isfinite(now) or not math.isfinite(self.started) or self.started < 0 or now < self.last:
            raise AcquisitionError("Invalid CI job clock")
        self.last = now
        return self.job_seconds - (now - self.started)

    def available(self, *, installation=False):
        return self.remaining() - DOWNSTREAM_RESERVE_SECONDS - CI_SAFETY_SECONDS - (
            0 if installation else INSTALL_SECONDS)

    def diagnostics(self):
        remaining = self.remaining()
        return {
            "ci_timing_source": "RUNNER_WORKER_KERNEL_START",
            "ci_job_elapsed_seconds": round(self.job_seconds - remaining, 6),
            "remaining_ci_job_budget_seconds": round(remaining, 6),
            "ci_job_cap_seconds": self.job_seconds,
            "installation_reserve_seconds": INSTALL_SECONDS,
            "downstream_reserve_seconds": DOWNSTREAM_RESERVE_SECONDS,
            "ci_safety_margin_seconds": CI_SAFETY_SECONDS,
            "ci_available_acquisition_seconds": round(remaining - INSTALL_SECONDS -
                DOWNSTREAM_RESERVE_SECONDS - CI_SAFETY_SECONDS, 6),
        }


def _ci_job_budget(*, environ=None, proc=Path("/proc"), pid=None, ticks=None, job_clock=None,
                   expected_job="build-and-test", job_seconds=CI_JOB_SECONDS):
    """A per-job Runner.Worker ancestor predates setup; no wall-clock/env timestamp."""
    env = os.environ if environ is None else environ
    if "GITHUB_ACTIONS" not in env and not any(env.get(k) for k in ("GITHUB_RUN_ID", "GITHUB_JOB")):
        return None  # Supported local/offline invocation, not an alternate CI path.
    if (env.get("GITHUB_ACTIONS") != "true" or env.get("GITHUB_JOB") != expected_job
            or env.get("RUNNER_OS") != "Linux"):
        raise AcquisitionError("Missing or inconsistent GitHub CI timing context")
    try:
        pid = os.getpid() if pid is None else pid
        ticks = os.sysconf("SC_CLK_TCK") if ticks is None else ticks
        if not isinstance(ticks, int) or ticks <= 0:
            raise ValueError
        if job_clock is None:
            job_clock = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
        seen = set()
        child_started = None
        for _ in range(64):
            if not isinstance(pid, int) or pid <= 1 or pid in seen:
                raise ValueError
            seen.add(pid)
            head, separator, tail = (proc / str(pid) / "stat").read_text().rpartition(")")
            fields = tail.split()
            if not separator or not head.startswith(f"{pid} (") or len(fields) < 20:
                raise ValueError
            parent, started = int(fields[1]), int(fields[19])  # stat fields4 and22
            if parent < 0 or started <= 0 or (child_started is not None and started > child_started):
                raise ValueError
            if Path(os.readlink(proc / str(pid) / "exe")).name == "Runner.Worker":
                # One extra clock tick conservatively covers start-time quantization.
                return _CIJobBudget((started - 1) / ticks, job_clock, job_seconds)
            child_started, pid = started, parent
    except (OSError, ValueError, TypeError, AttributeError, IndexError):
        raise AcquisitionError("Missing or malformed CI job timing source") from None
    raise AcquisitionError("Missing per-job CI worker timing source")


class _AcquisitionDiagnostics:
    """Numeric/enum-only stderr observations; never commands, output or environment."""
    def __init__(self, clock, helper, gnu_timeout=False):
        self.clock, self.helper, self.gnu_timeout = clock, helper, gnu_timeout
        self.started = clock()
        self.deadline = None
        self.ci_budget = None
        self.ci_timing_source = "NOT_OBSERVED"
        self.stage, self.attempt, self.limit = "validation", 0, None
        self.command_elapsed = None
        self.classification = "NOT_EVALUATED"
        self.plan_count = self.plan_bytes = None
        self.verified_count = self.verified_bytes = None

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
            "planned_package_count": self.plan_count, "planned_bytes": self.plan_bytes,
            "last_verified_complete_package_count": self.verified_count,
            "last_verified_complete_bytes": self.verified_bytes,
            "remaining_unverified_package_count": self.plan_count - self.verified_count
                if self.plan_count is not None and self.verified_count is not None else None,
            "remaining_unverified_bytes": self.plan_bytes - self.verified_bytes
                if self.plan_bytes is not None and self.verified_bytes is not None else None,

        }
        record["ci_timing_source"] = self.ci_timing_source
        if self.ci_budget is not None:
            try:
                record.update(self.ci_budget.diagnostics())
            except AcquisitionError:
                record["ci_timing_source"] = "INVALID_CLOCK"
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


def package_plan(output: str) -> dict[str, tuple[str, int, str]]:
    """APT resolves dependencies and supplies authenticated expected SHA256/size."""
    plan = {}
    for line in output.splitlines():
        if not line.startswith("'"):
            continue  # APT's normal resolver/progress output, never package metadata.
        parts = shlex.split(line)
        if len(parts) != 4:
            raise AcquisitionError("Malformed APT URI plan")
        url, name, size, digest = parts
        parsed = urlsplit(url)
        path = unquote(parsed.path)
        if (parsed.scheme != "https" or parsed.netloc != "snapshot.ubuntu.com"
                or parsed.query or parsed.fragment or ".." in path.split("/")
                or not re.fullmatch(r"/ubuntu/" + SNAPSHOT + r"/pool/(?:main|universe)/[A-Za-z0-9_+.:~%/-]+\.deb", path)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_+.:~%-]*\.deb", name)
                or not size.isdecimal() or int(size) <= 0
                or not re.fullmatch(r"SHA256:[a-fA-F0-9]{64}", digest)
                or name in plan):
            raise AcquisitionError("Untrusted origin, filename, size or hash in APT plan")
        plan[name] = (url, int(size), digest.split(":", 1)[1].lower())
    return plan


def check_cache(cache: Path, plan, *, complete: bool) -> None:
    for path in cache.iterdir():
        if path.name in ("partial", "lock"):
            if path.is_symlink() or (path.name == "partial" and not path.is_dir()) or (path.name == "lock" and not path.is_file()):
                raise AcquisitionError("Unsafe cache control path")
            continue
        if path.is_symlink() or not path.is_file() or path.name not in plan:
            raise AcquisitionError("Unexpected cache entry")
        _, size, digest = plan[path.name]
        if path.stat().st_size != size or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise AcquisitionError("Cached package size/SHA256 mismatch")
    if complete and any(not (cache / name).is_file() for name in plan):
        raise AcquisitionError("Incomplete package acquisition")


def transient_only(diagnostics: str, plan) -> bool:
    allowed_urls = {value[0] for value in plan.values()}
    failures = 0
    for raw in diagnostics.splitlines():
        line = raw.strip()
        if not line:
            continue
        if any(marker in line.lower() for marker in (
            "hash sum mismatch", "size mismatch", "unexpected size", "signature", "no_pubkey",
            "badsig", "unauthenticated", "not signed", "certificate", "tls", "error:")):
            return False
        if "Failed to fetch" in line:
            match = re.fullmatch(r"[EW]: Failed to fetch (\S+)\s+(500|502|503|504)\s+.+", line)
            if match is None or match[1] not in allowed_urls:
                return False
            failures += 1
        elif line.startswith(("E:", "W:")) and line != SUMMARY:
            return False
        elif line != SUMMARY and (re.search(r"\b(error|failed|failure|fatal|mismatch)\b", line, re.I)
                or not (raw.startswith("  ") or line.startswith(("Reading ", "Building ", "The following ",
                    "Suggested packages:", "Recommended packages:", "Need to get ", "After this operation",
                    "Get:", "Ign:", "Err:", "Fetched ")) or re.match(r"^\d+ upgraded,", line))):
            return False
    return failures > 0


def acquire_and_install(qa: Path, lists: Path, cache: Path, packages: list[str], *,
                        runner=subprocess.run, clock=time.monotonic, sleeper=time.sleep, verified_plan=None) -> None:
    observer = _AcquisitionDiagnostics(clock, "package", gnu_timeout=True)
    try:
        observer.stage = "ci_timing"
        observer.ci_budget = _ci_job_budget()
        observer.ci_timing_source = "LOCAL_NOT_CONFIGURED"
        if observer.ci_budget is not None:
            observer.emit("decision", "CI_JOB_CLOCK_VERIFIED")
        observer.stage = "validation"
        _acquire_and_install(qa, lists, cache, packages, runner=runner, clock=clock,
                             sleeper=sleeper, observer=observer, verified_plan=verified_plan)
    except Exception as exc:
        observer.emit("helper_end", "FAIL_CLOSED", error_type=type(exc).__name__)
        raise
    observer.emit("helper_end", "COMPLETED")


def _acquire_and_install(qa, lists, cache, packages, *, runner, clock, sleeper, observer, verified_plan=None):
    qa, lists, cache = qa.resolve(), lists.absolute(), cache.absolute()
    expected_sources = "".join(
        f"deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/{SNAPSHOT} {suite} main universe\n"
        for suite in ("noble", "noble-updates", "noble-security"))
    if ((qa / "sources.list").is_symlink() or (qa / "sources.list").read_text() != expected_sources
            or lists.is_symlink() or lists.parent != qa or not lists.is_dir()
            or cache.is_symlink() or cache.parent != qa or not cache.is_dir()
            or (verified_plan is None and set(p.name for p in cache.iterdir()) != {"partial"})
            or (cache / "partial").is_symlink() or not (cache / "partial").is_dir()):
        raise AcquisitionError("Require isolated fresh cache and pinned source/index paths")
    definition = json.loads(Path(__file__).with_name("p2_006_qa_environment.json").read_text())
    if (definition["snapshot"] != SNAPSHOT or definition["ubuntu"] != "24.04"
            or definition["architecture"] != "amd64"
            or packages != [f"{name}={version}" for name, version in definition["packages"].items()]):
        raise AcquisitionError("Exact pinned installation request required")
    base = ["apt-get", "-o", f"Dir::Etc::sourcelist={qa / 'sources.list'}",
            "-o", "Dir::Etc::sourceparts=-", "-o", f"Dir::State::lists={lists}",
            "-o", f"Dir::Cache::archives={cache}", "-o", "Acquire::Check-Valid-Until=false",
            "-o", "Acquire::ForceHash=sha256", "-o", "Acquire::Retries=0",
            "-o", "Acquire::http::Timeout=30", "-o", "Acquire::https::Timeout=30"]
    request = ["install", "-y", "--no-install-recommends", "--allow-downgrades", *packages]
    deadline = clock() + BUDGET_SECONDS
    observer.deadline = deadline

    def bounded(extra, limit):
        observer.stage = "plan" if "--print-uris" in extra else "offline_install" if "--no-download" in extra else "download"
        if observer.stage != "download":
            observer.attempt = 1
        if observer.ci_budget is not None:
            limit = min(limit, observer.ci_budget.available(
                installation=observer.stage == "offline_install"))
            if limit <= 5:
                observer.emit("decision", "CI_BUDGET_EXHAUSTED")
                raise AcquisitionError("Insufficient CI job budget preserving downstream reserve")
        if limit <= 5:
            raise AcquisitionError("Insufficient time to terminate APT safely")
        # GNU timeout runs as root and terminates APT's process group, including
        # acquire workers. Killing only Python's sudo child can leave APT alive.
        return observer.invoke(runner, ["sudo", "timeout", "--signal=TERM", "--kill-after=5s",
                       f"{limit - 5}s", *base, *extra, *request],
                      text=True, capture_output=True, check=False, timeout=limit,
                      env={**os.environ, "LC_ALL": "C"})

    def run(extra, timeout):
        remaining = deadline - clock()
        if remaining <= 0:
            observer.emit("decision", "BUDGET_EXHAUSTED")
            raise AcquisitionError("Package acquisition time budget exhausted")
        result = bounded(extra, min(timeout, remaining))
        if clock() >= deadline:
            observer.emit("decision", "BUDGET_EXHAUSTED", returncode=result.returncode)
            raise AcquisitionError("Package acquisition time budget exhausted")
        if observer.ci_budget is not None and observer.ci_budget.available() < 0:
            print(result.stdout + result.stderr, file=sys.stderr)
            observer.emit("decision", "CI_BUDGET_EXHAUSTED", returncode=result.returncode)
            raise AcquisitionError("CI job budget exhausted preserving installation/downstream reserve")
        return result

    if verified_plan is None:
        resolved = run(["--print-uris", "--download-only"], 30)
        if resolved.returncode or any(line.startswith(("E:", "W:")) for line in (resolved.stdout + resolved.stderr).splitlines()):
            print(resolved.stdout + resolved.stderr, file=sys.stderr)
            raise AcquisitionError("APT plan resolution failed")
        plan = package_plan(resolved.stdout)
    else:
        # Caller resolved the actual native consumer plan BEFORE populating the cache.
        # APT omits cached files from --print-uris; do not resolve again against it.
        serialized = "\n".join(f"'{u}' {n} {z} SHA256:{h}" for n,(u,z,h) in verified_plan.items())
        plan = package_plan(serialized)
        if plan != verified_plan:
            raise AcquisitionError("Invalid verified consumer plan")
        resolved = subprocess.CompletedProcess([], 0, "", "")
        observer.stage, observer.attempt = "plan", 1
    observer.plan_count = len(plan)
    observer.plan_bytes = sum(item[1] for item in plan.values())
    observer.emit("plan_summary", "RESOLVED", returncode=resolved.returncode)

    def verified_cache_metrics():
        # Called only after the existing integrity check; partial files are not counted.
        complete = [item for name, item in plan.items() if (cache / name).is_file()]
        observer.verified_count = len(complete)
        observer.verified_bytes = sum(item[1] for item in complete)
        observer.emit("cache_summary", "INTEGRITY_CHECKED_COMPLETE_FILES_ONLY")

    if verified_plan is not None:
        check_cache(cache, plan, complete=True)
        verified_cache_metrics()
        observer.emit("decision", "RESTORE_COMPLETE_NO_NETWORK")
    for attempt in (range(3) if verified_plan is None else range(0)):
        observer.stage, observer.attempt = "download", attempt + 1
        observer.limit, observer.command_elapsed = None, None
        observer.classification = "NOT_EVALUATED"
        check_cache(cache, plan, complete=False)
        verified_cache_metrics()
        result = run(["--download-only"], ATTEMPT_SECONDS)
        diagnostic = result.stdout + "\n" + result.stderr
        print(f"[P2-006 package acquisition {attempt + 1}/3]\n{diagnostic}", file=sys.stderr)
        check_cache(cache, plan, complete=False)  # Bad completed files never survive as trusted cache.
        verified_cache_metrics()
        if result.returncode == 0 and not any(line.startswith(("E:", "W:")) for line in diagnostic.splitlines()):
            check_cache(cache, plan, complete=True)
            observer.classification = "SUCCESS_VERIFIED_CACHE"
            observer.emit("decision", "ACQUIRED", returncode=result.returncode)
            break
        if result.returncode == 124 or not transient_only(diagnostic, plan):
            observer.classification = "NON_TRANSIENT_OR_MIXED"
            observer.emit("decision", "FAIL_CLOSED", returncode=result.returncode)
            raise AcquisitionError("Non-transient or mixed package acquisition failure")
        observer.classification = "TRANSIENT_ONLY"
        observer.emit("decision", "RETRY_EXHAUSTED" if attempt == 2 else "RETRY",
                      returncode=result.returncode)
        if attempt == 2:
            raise AcquisitionError("Package acquisition exhausted 3 attempts")
        delay = BACKOFF[attempt]
        if clock() + delay >= deadline:
            raise AcquisitionError("Package acquisition time budget exhausted")
        if observer.ci_budget is not None and observer.ci_budget.available() <= delay + 5:
            observer.emit("decision", "CI_BUDGET_EXHAUSTED")
            raise AcquisitionError("Insufficient CI job budget for retry backoff")
        sleeper(delay)
    check_cache(cache, plan, complete=True)
    # Native APT may install only already acquired archives; never retry dpkg/install errors.
    if clock() >= deadline:
        observer.emit("decision", "BUDGET_EXHAUSTED")
        raise AcquisitionError("Package acquisition time budget exhausted")
    observer.classification = "INSTALL_NOT_RETRIED"
    installed = bounded(["--no-download"], INSTALL_SECONDS)
    print(installed.stdout + installed.stderr, file=sys.stderr)
    if observer.ci_budget is not None and observer.ci_budget.available(installation=True) < 0:
        observer.emit("decision", "CI_BUDGET_EXHAUSTED", returncode=installed.returncode)
        raise AcquisitionError("CI job budget exhausted preserving downstream reserve")
    if installed.returncode:
        raise AcquisitionError("Offline installation failed; not retried")


def main() -> int:
    started = time.monotonic()
    try:
        acquire_and_install(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
    except (AcquisitionError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        detail = "Python subprocess.TimeoutExpired (command withheld)" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        print(f"P2-006 package stage FAILURE: {detail}", file=sys.stderr)
        _python_exit("package", 1, started)
        return 1
    _python_exit("package", 0, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
