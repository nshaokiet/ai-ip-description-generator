"""CI-only APT package stage v1.0.1: native resolver/download, verified cache, offline install."""
from __future__ import annotations

import hashlib
import json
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
ATTEMPT_SECONDS = 150
SUMMARY = "E: Unable to fetch some archives, maybe run apt-get update or try with --fix-missing?"


class AcquisitionError(RuntimeError):
    pass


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
                        runner=subprocess.run, clock=time.monotonic, sleeper=time.sleep) -> None:
    qa, lists, cache = qa.resolve(), lists.absolute(), cache.absolute()
    expected_sources = "".join(
        f"deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/{SNAPSHOT} {suite} main universe\n"
        for suite in ("noble", "noble-updates", "noble-security"))
    if ((qa / "sources.list").is_symlink() or (qa / "sources.list").read_text() != expected_sources
            or lists.is_symlink() or lists.parent != qa or not lists.is_dir()
            or cache.is_symlink() or cache.parent != qa or not cache.is_dir()
            or set(p.name for p in cache.iterdir()) != {"partial"}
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

    def bounded(extra, limit):
        if limit <= 5:
            raise AcquisitionError("Insufficient time to terminate APT safely")
        # GNU timeout runs as root and terminates APT's process group, including
        # acquire workers. Killing only Python's sudo child can leave APT alive.
        return runner(["sudo", "timeout", "--signal=TERM", "--kill-after=5s",
                       f"{limit - 5:g}s", *base, *extra, *request],
                      text=True, capture_output=True, check=False, timeout=limit,
                      env={**os.environ, "LC_ALL": "C"})

    def run(extra, timeout):
        remaining = deadline - clock()
        if remaining <= 0:
            raise AcquisitionError("Package acquisition time budget exhausted")
        result = bounded(extra, min(timeout, remaining))
        if clock() >= deadline:
            raise AcquisitionError("Package acquisition time budget exhausted")
        return result

    resolved = run(["--print-uris", "--download-only"], 30)
    if resolved.returncode or any(line.startswith(("E:", "W:")) for line in (resolved.stdout + resolved.stderr).splitlines()):
        print(resolved.stdout + resolved.stderr, file=sys.stderr)
        raise AcquisitionError("APT plan resolution failed")
    plan = package_plan(resolved.stdout)
    for attempt in range(3):
        check_cache(cache, plan, complete=False)
        result = run(["--download-only"], ATTEMPT_SECONDS)
        diagnostic = result.stdout + "\n" + result.stderr
        print(f"[P2-006 package acquisition {attempt + 1}/3]\n{diagnostic}", file=sys.stderr)
        check_cache(cache, plan, complete=False)  # Bad completed files never survive as trusted cache.
        if result.returncode == 0 and not any(line.startswith(("E:", "W:")) for line in diagnostic.splitlines()):
            check_cache(cache, plan, complete=True)
            break
        if not transient_only(diagnostic, plan):
            raise AcquisitionError("Non-transient or mixed package acquisition failure")
        if attempt == 2:
            raise AcquisitionError("Package acquisition exhausted 3 attempts")
        delay = BACKOFF[attempt]
        if clock() + delay >= deadline:
            raise AcquisitionError("Package acquisition time budget exhausted")
        sleeper(delay)
    check_cache(cache, plan, complete=True)
    # Native APT may install only already acquired archives; never retry dpkg/install errors.
    installed = bounded(["--no-download"], 120)
    print(installed.stdout + installed.stderr, file=sys.stderr)
    if installed.returncode:
        raise AcquisitionError("Offline installation failed; not retried")


if __name__ == "__main__":
    try:
        acquire_and_install(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
    except (AcquisitionError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"P2-006 package stage FAILURE: {exc}", file=sys.stderr)
        raise SystemExit(1)
