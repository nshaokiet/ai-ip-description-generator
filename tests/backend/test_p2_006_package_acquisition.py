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
