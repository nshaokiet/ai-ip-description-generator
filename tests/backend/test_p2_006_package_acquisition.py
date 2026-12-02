"""T01–T15: offline controlled APT responses; no network/sudo/dpkg executed."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("package_acquisition", HERE / "p2_006_package_acquisition.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Apt:
    def __init__(self, tmp, failures=()):
        self.qa = tmp / "apt"; self.qa.mkdir()
        (self.qa / "sources.list").write_text("".join(
            f"deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/{m.SNAPSHOT} {s} main universe\n"
            for s in ("noble", "noble-updates", "noble-security")))
        self.lists = self.qa / "lists-1"; self.lists.mkdir()
        self.cache = self.qa / "archives"; self.cache.mkdir(); (self.cache / "partial").mkdir()
        self.packages = [f"{k}={v}" for k, v in json.loads((HERE / "p2_006_qa_environment.json").read_text())["packages"].items()]
        self.contents = {f"test{i}_1_amd64.deb": b"!<arch>\n" + bytes([i]) for i in range(2)}
        self.urls = {n: f"https://snapshot.ubuntu.com/ubuntu/{m.SNAPSHOT}/pool/main/t/test/{n}" for n in self.contents}
        self.plan = "\n".join(f"'{self.urls[n]}' {n} {len(b)} SHA256:{hashlib.sha256(b).hexdigest()}" for n, b in self.contents.items())
        self.calls = []; self.failures = list(failures); self.on_download = None; self.install_code = 0

    def run(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        assert cmd[:4] == ["sudo", "timeout", "--signal=TERM", "--kill-after=5s"]
        assert cmd[5] == "apt-get"
        assert float(cmd[4][:-1]) + 5 == kwargs["timeout"]
        assert "Dir::Etc::sourceparts=-" in cmd and "Acquire::ForceHash=sha256" in cmd
        assert "Acquire::Retries=0" in cmd and "Acquire::https::Timeout=30" in cmd
        assert cmd[-len(self.packages):] == self.packages
        if "--print-uris" in cmd:
            return subprocess.CompletedProcess(cmd, 0, self.plan, "")
        if "--no-download" in cmd:
            m.check_cache(self.cache, m.package_plan(self.plan), complete=True)
            return subprocess.CompletedProcess(cmd, self.install_code, "", "")
        assert "--download-only" in cmd and kwargs["timeout"] <= 150
        if self.on_download:
            self.on_download(self)
        if self.failures:
            failure = self.failures.pop(0)
            if failure:
                return subprocess.CompletedProcess(cmd, 100, "", failure)
        for name, body in self.contents.items():
            if not (self.cache / name).exists(): (self.cache / name).write_bytes(body)
        return subprocess.CompletedProcess(cmd, 0, "Download complete", "")

    def execute(self, **kw):
        return m.acquire_and_install(self.qa, self.lists, self.cache, self.packages,
                                     runner=self.run, sleeper=lambda _: None, **kw)

    def transient(self, code=503):
        return f"E: Failed to fetch {next(iter(self.urls.values()))}  {code} Server Error\n{m.SUMMARY}"

    def installed(self): return sum("--no-download" in c for c, _ in self.calls)


def test_t01_first_success_and_t10_t11_t12_exact_offline_sequence(tmp_path):
    a = Apt(tmp_path); a.execute()
    assert len(a.calls) == 3 and a.installed() == 1
    assert "--print-uris" in a.calls[0][0] and "--download-only" in a.calls[1][0]
    assert "--no-download" in a.calls[2][0] and "--download-only" not in a.calls[2][0]
    assert all("--no-install-recommends" in c and "--allow-downgrades" in c for c, _ in a.calls)


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_t02_t03_transient_then_success(tmp_path, code):
    a = Apt(tmp_path); a.failures = [a.transient(code)]; a.execute()
    assert len(a.calls) == 4 and a.installed() == 1


def test_t04_exhaustion_no_install(tmp_path):
    a = Apt(tmp_path); a.failures = [a.transient()] * 3
    with pytest.raises(m.AcquisitionError, match="exhausted"): a.execute()
    assert len(a.calls) == 4 and a.installed() == 0


@pytest.mark.parametrize("bad", ["E: Hash Sum mismatch", "E: BADSIG", "W: NO_PUBKEY x",
    "E: Invalid signature", "E: File has unexpected size", "E: Unknown failure", "unrecognized problem",
    "E: Permanent error", "E: Certificate verification failed"])
def test_t05_t06_t07_security_unknown_mixed_fail_without_retry(tmp_path, bad):
    a = Apt(tmp_path); a.failures = [a.transient() + "\n" + bad]
    with pytest.raises(m.AcquisitionError, match="Non-transient"): a.execute()
    assert len(a.calls) == 2 and a.installed() == 0


@pytest.mark.parametrize("code", [401, 403, 404, 429])
def test_t06_permanent_http_failure(tmp_path, code):
    a = Apt(tmp_path); a.failures = [a.transient(code)]
    with pytest.raises(m.AcquisitionError): a.execute()
    assert len(a.calls) == 2 and not a.installed()


def test_t08_completed_cache_reused_and_rehashed(tmp_path):
    a = Apt(tmp_path); a.failures = [a.transient()]
    calls = []
    def download(a):
        path = a.cache / next(iter(a.contents))
        if not calls: path.write_bytes(next(iter(a.contents.values())))
        else: assert path.read_bytes() == next(iter(a.contents.values()))
        calls.append(path.stat().st_mtime_ns)
    a.on_download = download; a.execute()
    assert calls[0] == calls[1] and a.installed() == 1


@pytest.mark.parametrize("mode", ["corrupt", "incomplete", "missing", "unplanned"])
def test_t09_unverified_archives_never_accepted(tmp_path, mode):
    a = Apt(tmp_path)
    def download(a):
        first = next(iter(a.contents))
        if mode == "missing":
            a.failures.append(a.transient()); (a.cache / "partial" / first).write_bytes(b"partial")
        elif mode == "unplanned": (a.cache / "other.deb").write_bytes(b"unexpected")
        else: (a.cache / first).write_bytes(b"x" * (len(a.contents[first]) if mode == "corrupt" else 1))
    a.on_download = download
    with pytest.raises(m.AcquisitionError): a.execute()
    assert not a.installed()


@pytest.mark.parametrize("change", ["origin", "snapshot", "hash", "size", "filename"])
def test_t10_plan_input_fail_closed(tmp_path, change):
    a = Apt(tmp_path)
    a.plan = {"origin": a.plan.replace("snapshot.ubuntu.com", "evil.invalid"),
              "snapshot": a.plan.replace(m.SNAPSHOT, "20261010T000000Z"),
              "hash": a.plan.replace("SHA256:", "MD5Sum:"),
              "size": a.plan.replace(" 9 SHA256:", " 0 SHA256:"),
              "filename": a.plan.replace("' test0_", "' ../test0_")}[change]
    with pytest.raises(m.AcquisitionError): a.execute()
    assert len(a.calls) == 1 and not a.installed()


def test_changed_pins_rejected_before_apt(tmp_path):
    a = Apt(tmp_path); a.packages[0] += "bad"
    with pytest.raises(m.AcquisitionError): a.execute()
    assert not a.calls


def test_install_failure_not_retried(tmp_path):
    a = Apt(tmp_path); a.install_code = 100
    with pytest.raises(m.AcquisitionError, match="Offline installation failed"): a.execute()
    assert len(a.calls) == 3


def test_t15_timeout_not_install_or_retry(tmp_path):
    a = Apt(tmp_path)
    def timed(*args, **kw): raise subprocess.TimeoutExpired(args[0], kw['timeout'])
    with pytest.raises(subprocess.TimeoutExpired):
        m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=timed)
    assert not a.installed()


def test_t15_overall_deadline_prevents_retry(tmp_path):
    a = Apt(tmp_path); ticks = [0]
    a.on_download = lambda _: ticks.__setitem__(0, 481)
    with pytest.raises(m.AcquisitionError, match="budget exhausted"): a.execute(clock=lambda: ticks[0])
    assert len(a.calls) == 2 and not a.installed()


def test_t15_backoff_and_attempt_timeouts(tmp_path):
    a = Apt(tmp_path); a.failures = [a.transient(), a.transient(504)]
    delays = []
    m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=a.run, sleeper=delays.append)
    assert delays == [2, 5]
    assert [kw['timeout'] for _, kw in a.calls] == [30, 150, 150, 150, 120]


@pytest.mark.parametrize('kind', ['sources', 'cache', 'lists'])
def test_t10_wrong_input_paths_fail_before_resolution(tmp_path, kind):
    a = Apt(tmp_path)
    if kind == 'sources': (a.qa / 'sources.list').write_text('deb https://evil.invalid noble main\n')
    elif kind == 'cache': (a.cache / 'foreign.deb').write_bytes(b'cache injection')
    else: a.lists = tmp_path / 'foreign'; a.lists.mkdir()
    with pytest.raises(m.AcquisitionError): a.execute()
    assert not a.calls


def test_t13_t14_installer_preserves_index_and_environment_verification():
    text = (HERE / 'install_p2_006_qa.sh').read_text()
    index = text.index('verified_lists="$(python ')
    acquire = text.index('python "$root/tests/backend/p2_006_package_acquisition.py"')
    assert index < acquire < text.index('python "$root/tests/backend/verify_p2_006_qa_environment.py"')
    assert 'sudo install -d -o _apt -g root -m 700' in text
    assert 'set -euo pipefail' in text
    assert 'signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg' in text


def test_runner_private_temp_cannot_force_root_download_fallback():
    text = (HERE / 'install_p2_006_qa.sh').read_text()
    assert 'mktemp -d /tmp/p2-006-apt.XXXXXX' in text
    assert '${RUNNER_TEMP:?' not in text
    assert text.index('sudo -u _apt test -x "$qa_apt"') < text.index('verified_lists="$(python ')
    assert text.index('sudo -u _apt test -w "$archives/partial"') < text.index('python "$root/tests/backend/p2_006_package_acquisition.py"')


def test_unsandboxed_root_warning_is_not_accepted_even_after_complete_download(tmp_path):
    a = Apt(tmp_path)
    original = a.run
    def warned(cmd, **kw):
        result = original(cmd, **kw)
        if '--download-only' in cmd and '--print-uris' not in cmd:
            result.stderr = "W: Download is performed unsandboxed as root as file '/private/partial/test.deb' couldn't be accessed by user '_apt'. - pkgAcquire::Run (13: Permission denied)"
        return result
    with pytest.raises(m.AcquisitionError, match='Non-transient'):
        m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=warned)
    assert not a.installed()


# CI-ACQUISITION-DIAGNOSTICS-001: no real APT, timeout process or network.
def diagnostic_records(captured):
    return [json.loads(line.split(" ", 1)[1]) for line in captured.err.splitlines()
            if line.startswith("P2-006_ACQUISITION_DIAGNOSTIC ")]


def test_diagnostic_success_timing_limits_and_install_scope(tmp_path, capsys):
    a = Apt(tmp_path); ticks = [0.0]; original = a.run
    def run(cmd, **kw):
        ticks[0] += 1.25 if "--print-uris" in cmd else 3 if "--no-download" in cmd else 2.5
        return original(cmd, **kw)
    m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=run,
                          clock=lambda: ticks[0], sleeper=lambda _: None)
    captured = capsys.readouterr(); records = diagnostic_records(captured)
    ends = [r for r in records if r["event"] == "command_end"]
    assert captured.out == "" and a.installed() == 1
    assert [r["stage"] for r in ends] == ["plan", "download", "offline_install"]
    assert [r["effective_attempt_limit_seconds"] for r in ends] == [30, 150, 120]
    assert [r["term_deadline_seconds"] for r in ends] == [25, 145, 115]
    assert [r["command_elapsed_seconds"] for r in ends] == [1.25, 2.5, 3]
    assert ends[1]["remaining_acquisition_budget_seconds"] == 476.25
    assert ends[2]["installation_outside_acquisition_budget"] is True
    assert all(r["wrapper_returncode"] == 0 and r["native_apt_exit_code"] == "NOT_OBSERVED" for r in ends)
    assert records[-1]["disposition"] == "COMPLETED"
    cache = [r for r in records if r["event"] == "cache_summary"]
    assert cache[0]["last_verified_complete_package_count"] == 0
    assert cache[-1]["last_verified_complete_package_count"] == 2
    assert cache[-1]["remaining_unverified_package_count"] == 0
    assert cache[-1]["last_verified_complete_bytes"] == sum(len(b) for b in a.contents.values())


@pytest.mark.parametrize("code,indicator,signal,shell_signal", [
    (100, "NOT_OBSERVED", None, None), (124, "EXIT_124_TIMEOUT_STATUS", None, None),
    (137, "EXIT_137_KILL_INDICATOR", None, 9), (143, "NOT_OBSERVED", None, 15),
    (-15, "NOT_OBSERVED", 15, None),
])
def test_diagnostic_nonzero_wrapper_status_never_native_or_new_retry(tmp_path, capsys, code, indicator, signal, shell_signal):
    a = Apt(tmp_path); original = a.run
    def run(cmd, **kw):
        if "--print-uris" in cmd: return original(cmd, **kw)
        a.calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, code, "", "unrecognized problem")
    with pytest.raises(m.AcquisitionError, match="Non-transient"):
        m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=run)
    records = diagnostic_records(capsys.readouterr())
    end = [r for r in records if r["stage"] == "download" and r["event"] == "command_end"][0]
    assert end["wrapper_returncode"] == code and end["native_apt_exit_code"] == "NOT_OBSERVED"
    assert end["gnu_timeout_indicator"] == indicator
    assert end["wrapper_signal"] == signal and end["shell_signal_indicator"] == shell_signal
    assert any(r["retry_classification"] == "NON_TRANSIENT_OR_MIXED" for r in records)
    assert len(a.calls) == 2 and a.installed() == 0


@pytest.mark.parametrize("stage", ["plan", "download", "offline_install"])
def test_diagnostic_python_timeout_has_no_fabricated_code_or_secret(tmp_path, capsys, stage):
    a = Apt(tmp_path); original = a.run
    def run(cmd, **kw):
        actual = "plan" if "--print-uris" in cmd else "offline_install" if "--no-download" in cmd else "download"
        if actual == stage:
            a.calls.append((cmd, kw))
            raise subprocess.TimeoutExpired(["/private/SECRET_COMMAND"], kw["timeout"])
        return original(cmd, **kw)
    with pytest.raises(subprocess.TimeoutExpired):
        m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=run)
    records = diagnostic_records(capsys.readouterr()); timed = [r for r in records if r.get("python_timeout_expired")]
    assert len(timed) == 1 and timed[0]["stage"] == stage
    assert timed[0]["wrapper_returncode"] is None and timed[0]["native_apt_exit_code"] == "NOT_OBSERVED"
    assert records[-1]["disposition"] == "FAIL_CLOSED"
    assert "SECRET" not in json.dumps(records) and "/private" not in json.dumps(records)
    assert a.installed() == (1 if stage == "offline_install" else 0)


def test_diagnostic_exhaustion_preserves_exact_attempts_backoff_and_limits(tmp_path, capsys):
    a = Apt(tmp_path); a.failures = [a.transient()] * 3; delays = []
    with pytest.raises(m.AcquisitionError, match="exhausted"):
        m.acquire_and_install(a.qa, a.lists, a.cache, a.packages, runner=a.run, sleeper=delays.append)
    records = diagnostic_records(capsys.readouterr())
    decisions = [r for r in records if r["event"] == "decision"]
    assert [r["disposition"] for r in decisions] == ["RETRY", "RETRY", "RETRY_EXHAUSTED"]
    assert all(r["wrapper_returncode"] == 100 and r["retry_classification"] == "TRANSIENT_ONLY" for r in decisions)
    assert delays == [2, 5] and [kw["timeout"] for _, kw in a.calls] == [30, 150, 150, 150]
    assert records[-1]["disposition"] == "FAIL_CLOSED" and a.installed() == 0


def test_diagnostic_integrity_rejection_and_install_failure_remain_fail_closed(tmp_path, capsys):
    a = Apt(tmp_path); a.on_download = lambda obj: (obj.cache / next(iter(obj.contents))).write_bytes(b"bad")
    with pytest.raises(m.AcquisitionError, match="mismatch"): a.execute()
    records = diagnostic_records(capsys.readouterr())
    assert records[-1]["disposition"] == "FAIL_CLOSED" and len(a.calls) == 2 and not a.installed()


def test_diagnostic_python_entrypoint_exit_and_command_redaction(monkeypatch, capsys):
    monkeypatch.setattr(m.sys, "argv", ["helper", "qa", "lists", "cache", "pin=1"])
    def timeout(*a, **kw): raise subprocess.TimeoutExpired(["/private/SECRET"], 150)
    monkeypatch.setattr(m, "acquire_and_install", timeout)
    assert m.main() == 1
    captured = capsys.readouterr(); assert "SECRET" not in captured.err and "/private" not in captured.err
    assert diagnostic_records(captured)[-1]["python_wrapper_exit_code"] == 1
    monkeypatch.setattr(m, "acquire_and_install", lambda *a, **kw: None)
    assert m.main() == 0
    assert diagnostic_records(capsys.readouterr())[-1]["python_wrapper_exit_code"] == 0


def test_diagnostic_install_nonzero_is_reported_and_never_retried(tmp_path, capsys):
    a = Apt(tmp_path); a.install_code = 100
    with pytest.raises(m.AcquisitionError, match="Offline installation failed"): a.execute()
    records = diagnostic_records(capsys.readouterr())
    install = [r for r in records if r["stage"] == "offline_install" and r["event"] == "command_end"]
    assert len(install) == 1 and install[0]["wrapper_returncode"] == 100
    assert install[0]["retry_classification"] == "INSTALL_NOT_RETRIED"
    assert records[-1]["disposition"] == "FAIL_CLOSED" and a.installed() == 1
