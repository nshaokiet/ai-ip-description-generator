"""T01â€“T15: offline controlled APT responses; no network/sudo/dpkg executed."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import subprocess

import pytest

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("package_acquisition", HERE / "p2_006_package_acquisition.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.fixture(autouse=True)
def isolated_local_timing_context(monkeypatch):
    # Unit fake runners remain independent of the actual host CI job clock.
    for name in ("GITHUB_ACTIONS", "GITHUB_RUN_ID", "GITHUB_JOB", "RUNNER_OS"):
        monkeypatch.delenv(name, raising=False)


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
        assert float(cmd[4][:-1]) + 5 == pytest.approx(kwargs["timeout"], abs=1e-9)
        assert "Dir::Etc::sourceparts=-" in cmd and "Acquire::ForceHash=sha256" in cmd
        assert "Acquire::Retries=0" in cmd and "Acquire::https::Timeout=30" in cmd
        assert cmd[-len(self.packages):] == self.packages
        if "--print-uris" in cmd:
            return subprocess.CompletedProcess(cmd, 0, self.plan, "")
        if "--no-download" in cmd:
            m.check_cache(self.cache, m.package_plan(self.plan), complete=True)
            return subprocess.CompletedProcess(cmd, self.install_code, "", "")
        assert "--download-only" in cmd and kwargs["timeout"] <= 300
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
    assert [kw['timeout'] for _, kw in a.calls] == [30, 300, 300, 300, 120]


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
    assert [r["effective_attempt_limit_seconds"] for r in ends] == [30, 300, 120]
    assert [r["term_deadline_seconds"] for r in ends] == [25, 295, 115]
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
    assert delays == [2, 5] and [kw["timeout"] for _, kw in a.calls] == [30, 300, 300, 300]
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


# Controlled PR180 budget experiment: deterministic offline job/kernel timing.
CI_CONTEXT = {"GITHUB_ACTIONS": "true", "GITHUB_JOB": "build-and-test", "RUNNER_OS": "Linux"}


def fake_proc(tmp_path, monkeypatch):
    proc = tmp_path / "proc"; proc.mkdir()
    def write(pid, parent, started, name="process ) with spaces"):
        folder = proc / str(pid); folder.mkdir(exist_ok=True)
        fields = ["0"] * 20
        fields[0], fields[1], fields[19] = "S", str(parent), str(started)
        (folder / "stat").write_text(f"{pid} ({name}) " + " ".join(fields))
    write(400, 399, 95000); write(399, 398, 93000); write(398, 1, 10000)
    names = {400: "python", 399: "bash", 398: "Runner.Worker"}
    monkeypatch.setattr(m.os, "readlink", lambda path: "/trusted/bin/" + names[int(Path(path).parent.name)])
    return proc, write, names


def test_ci_clock_covers_prior_setup_from_worker_start(tmp_path, monkeypatch):
    proc, _, _ = fake_proc(tmp_path, monkeypatch)
    budget = m._ci_job_budget(environ=CI_CONTEXT, proc=proc, pid=400, ticks=100, job_clock=lambda:1000.)
    #900s before helper entry are counted, including one conservative clock tick.
    assert budget.remaining() == pytest.approx(1499.99)
    assert budget.available() == pytest.approx(919.99)
    assert budget.diagnostics()["ci_timing_source"] == "RUNNER_WORKER_KERNEL_START"


@pytest.mark.parametrize("context", [
    {"GITHUB_JOB":"build-and-test"},
    {**CI_CONTEXT,"GITHUB_ACTIONS":"false"},
    {**CI_CONTEXT,"GITHUB_JOB":"different"},
    {**CI_CONTEXT,"RUNNER_OS":"Windows"},
    {k:v for k,v in CI_CONTEXT.items() if k != "RUNNER_OS"},
])
def test_ci_context_missing_or_inconsistent_fails_closed(context):
    with pytest.raises(m.AcquisitionError, match="timing context"):
        m._ci_job_budget(environ=context)


def test_local_timing_remains_supported():
    assert m._ci_job_budget(environ={}) is None


@pytest.mark.parametrize("bad", ["missing", "truncated", "wrong_pid", "nonnumeric", "zero_start",
    "cycle", "no_worker", "future", "younger_parent", "zero_ticks", "nan_clock"])
def test_ci_kernel_timing_missing_malformed_or_inconsistent_is_rejected(tmp_path, monkeypatch, bad):
    proc, write, names = fake_proc(tmp_path, monkeypatch)
    ticks, now = 100, 1000.
    if bad == "missing": (proc / "400/stat").unlink()
    elif bad == "truncated": (proc / "400/stat").write_text("400 (python) S 399")
    elif bad == "wrong_pid": (proc / "400/stat").write_text((proc / "400/stat").read_text().replace("400 (", "401 (",1))
    elif bad == "nonnumeric": write(400,399,"bad")
    elif bad == "zero_start": write(400,399,0)
    elif bad == "cycle": write(399,400,93000)
    elif bad == "no_worker": names[398]="unrelated"
    elif bad == "future": now=50.
    elif bad == "younger_parent": write(398,1,94000)
    elif bad == "zero_ticks": ticks=0
    elif bad == "nan_clock": now=float("nan")
    with pytest.raises(m.AcquisitionError):
        m._ci_job_budget(environ=CI_CONTEXT,proc=proc,pid=400,ticks=ticks,job_clock=lambda:now)


def test_ci_timing_read_failure_never_runs_apt(tmp_path, monkeypatch, capsys):
    a=Apt(tmp_path)
    def denied(): raise m.AcquisitionError("Missing or malformed CI job timing source")
    monkeypatch.setattr(m,"_ci_job_budget",denied)
    with pytest.raises(m.AcquisitionError): a.execute()
    assert not a.calls
    assert diagnostic_records(capsys.readouterr())[-1]["disposition"] == "FAIL_CLOSED"


def test_job_cap_precedes_300_and_preserves_install_downstream_safety(tmp_path, monkeypatch, capsys):
    a=Apt(tmp_path);ticks=[1600.];original=a.run
    budget=m._CIJobBudget(0.,lambda:ticks[0]);monkeypatch.setattr(m,"_ci_job_budget",lambda:budget)
    def run(cmd,**kw):
        ticks[0]+=10 if "--print-uris" in cmd else 60 if "--no-download" in cmd else 20
        return original(cmd,**kw)
    m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run,clock=lambda:ticks[0])
    assert [kw['timeout'] for _,kw in a.calls] == [30,210,120]
    assert float(a.calls[1][0][4][:-1]) == 205
    records=diagnostic_records(capsys.readouterr())
    start=next(r for r in records if r['stage']=='download' and r['event']=='command_start')
    assert start['ci_job_elapsed_seconds']==1610
    assert start['remaining_ci_job_budget_seconds']==790
    assert start['installation_reserve_seconds']==120 and start['downstream_reserve_seconds']==400
    assert start['ci_safety_margin_seconds']==60 and records[-1]['remaining_ci_job_budget_seconds']==710
    assert a.installed()==1


def test_full_300_limit_in_ci_when_all_budgets_allow(tmp_path,monkeypatch,capsys):
    a=Apt(tmp_path);budget=m._CIJobBudget(0.,lambda:1400.)
    monkeypatch.setattr(m,"_ci_job_budget",lambda:budget);a.execute()
    assert a.calls[1][1]['timeout']==300 and float(a.calls[1][0][4][:-1])==295
    assert a.calls[2][1]['timeout']==120
    assert diagnostic_records(capsys.readouterr())[-1]['remaining_ci_job_budget_seconds']==1000


def test_acquisition_clock_caps_retry_below_300(tmp_path):
    a=Apt(tmp_path);a.failures=[a.transient()];ticks=[0.];original=a.run
    def run(cmd,**kw):
        result=original(cmd,**kw)
        ticks[0]+=20 if '--print-uris' in cmd else 280 if result.returncode else 0
        return result
    delays=[]
    def sleep(delay):delays.append(delay);ticks[0]+=delay
    m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run,clock=lambda:ticks[0],sleeper=sleep)
    assert [kw['timeout'] for _,kw in a.calls]==[30,300,178,120]
    assert delays==[2] and a.installed()==1


def test_ci_retry_and_backoff_recalculate_remaining_job_budget(tmp_path,monkeypatch):
    a=Apt(tmp_path);a.failures=[a.transient()];ticks=[1400.];original=a.run
    monkeypatch.setattr(m,"_ci_job_budget",lambda:m._CIJobBudget(0.,lambda:ticks[0]))
    def run(cmd,**kw):
        result=original(cmd,**kw)
        ticks[0]+=1 if '--print-uris' in cmd else 200 if result.returncode else 0
        return result
    delays=[]
    def sleep(delay):delays.append(delay);ticks[0]+=delay
    m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run,clock=lambda:ticks[0],sleeper=sleep)
    assert [kw['timeout'] for _,kw in a.calls]==[30,300,217,120]
    assert delays==[2] and a.installed()==1


@pytest.mark.parametrize('elapsed',[1815.,1816.,2401.])
def test_insufficient_ci_reserve_fails_before_plan(tmp_path,monkeypatch,capsys,elapsed):
    a=Apt(tmp_path);monkeypatch.setattr(m,"_ci_job_budget",lambda:m._CIJobBudget(0.,lambda:elapsed))
    with pytest.raises(m.AcquisitionError,match='CI job budget'):a.execute()
    assert not a.calls and not a.installed()
    assert any(r['disposition']=='CI_BUDGET_EXHAUSTED' for r in diagnostic_records(capsys.readouterr()))


def test_ci_retry_backoff_cannot_consume_safe_termination_reserve(tmp_path,monkeypatch):
    a=Apt(tmp_path);a.failures=[a.transient()];ticks=[1800.];original=a.run;delays=[]
    monkeypatch.setattr(m,"_ci_job_budget",lambda:m._CIJobBudget(0.,lambda:ticks[0]))
    def run(cmd,**kw):
        result=original(cmd,**kw)
        if '--print-uris' not in cmd:ticks[0]+=14
        return result
    with pytest.raises(m.AcquisitionError,match='retry backoff'):
        m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run,clock=lambda:ticks[0],sleeper=delays.append)
    assert len(a.calls)==2 and not delays and not a.installed()


def test_job_clock_rollback_fails_closed_without_secret_data(tmp_path,monkeypatch,capsys):
    a=Apt(tmp_path);ticks=[900.];original=a.run
    monkeypatch.setattr(m,"_ci_job_budget",lambda:m._CIJobBudget(0.,lambda:ticks[0]))
    def run(cmd,**kw):ticks[0]-=1;return original(cmd,**kw)
    with pytest.raises(m.AcquisitionError,match='CI job clock'):
        m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run)
    assert len(a.calls)==1 and not a.installed()
    records=diagnostic_records(capsys.readouterr())
    assert records[-1]['ci_timing_source']=='INVALID_CLOCK'
    assert '/trusted' not in json.dumps(records)


def test_offline_install_guard_preserves_downstream_after_acquisition(tmp_path,monkeypatch):
    a=Apt(tmp_path);ticks=[1600.];original=a.run
    monkeypatch.setattr(m,"_ci_job_budget",lambda:m._CIJobBudget(0.,lambda:ticks[0]))
    def run(cmd,**kw):
        result=original(cmd,**kw)
        if '--download-only' in cmd and '--print-uris' not in cmd:ticks[0]=1935.
        return result
    with pytest.raises(m.AcquisitionError,match='installation/downstream reserve'):
        m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run)
    assert len(a.calls)==2 and not a.installed()


# Final authorized40min alignment: mandatory backend regression prevents drift.
def test_workflow_job_timeout_and_helper_budget_are_aligned():
    text=(HERE.parents[1]/'.github/workflows/ci.yml').read_text(encoding='utf-8')
    build=text.split('  build-and-test:\n',1)[1]
    matches=re.findall(r'^    timeout-minutes: (\d+)$',build,re.M)
    assert matches==['40'] and int(matches[0])*60==m.CI_JOB_SECONDS==2400
    mcp=text.split('  mcp-tests:\n',1)[1].split('  apt-bootstrap:\n',1)[0]
    assert re.findall(r'^    timeout-minutes: (\d+)$',mcp,re.M)==['15']
    assert (m.ATTEMPT_SECONDS,m.BUDGET_SECONDS,m.INSTALL_SECONDS,
            m.DOWNSTREAM_RESERVE_SECONDS,m.CI_SAFETY_SECONDS,m.BACKOFF)==(300,480,120,400,60,(2,5))


def test_previously_observed_prefix_now_allows_full300(tmp_path,monkeypatch,capsys):
    a=Apt(tmp_path);budget=m._CIJobBudget(0.,lambda:1127.614905)
    monkeypatch.setattr(m,'_ci_job_budget',lambda:budget);a.execute()
    assert budget.available()==pytest.approx(692.385095)
    assert a.calls[1][1]['timeout']==300 and float(a.calls[1][0][4][:-1])==295
    records=diagnostic_records(capsys.readouterr())
    assert records[-1]['ci_job_cap_seconds']==2400
    assert records[-1]['remaining_ci_job_budget_seconds']==pytest.approx(1272.385095)


def test_exit124_is_not_retried_even_with_recognized_http503_text(tmp_path,capsys):
    a=Apt(tmp_path);original=a.run
    def run(cmd,**kw):
        if '--print-uris' in cmd:return original(cmd,**kw)
        a.calls.append((cmd,kw))
        return subprocess.CompletedProcess(cmd,124,'',a.transient(503))
    with pytest.raises(m.AcquisitionError,match='Non-transient'):
        m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=run,sleeper=lambda _:pytest.fail('timeout retried'))
    assert len(a.calls)==2 and not a.installed()
    records=diagnostic_records(capsys.readouterr())
    assert any(r.get('wrapper_returncode')==124 and r['disposition']=='FAIL_CLOSED' for r in records)


def test_verified_consumer_plan_never_downloads_or_reresolves(tmp_path,capsys):
    a=Apt(tmp_path);plan=m.package_plan(a.plan)
    for name,data in a.contents.items():(a.cache/name).write_bytes(data)
    m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=a.run,verified_plan=plan)
    assert len(a.calls)==1 and a.installed()==1 and '--no-download' in a.calls[0][0]
    assert any(r['disposition']=='RESTORE_COMPLETE_NO_NETWORK' for r in diagnostic_records(capsys.readouterr()))


def test_verified_consumer_missing_archive_does_not_fetch(tmp_path):
    a=Apt(tmp_path)
    with pytest.raises(m.AcquisitionError,match='Incomplete'):
        m.acquire_and_install(a.qa,a.lists,a.cache,a.packages,runner=a.run,verified_plan=m.package_plan(a.plan))
    assert not a.calls


def test_seed_kernel_budget_profile_is_separate_from_acceptance(tmp_path,monkeypatch):
    budget=m._CIJobBudget(0.,lambda:1000.,2700)
    assert budget.remaining()==1700 and budget.diagnostics()['ci_job_cap_seconds']==2700
    assert m.CI_JOB_SECONDS==2400
