"""Synthetic offline adversarial fixtures;no Ubuntu packages or network acquired."""
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile
import pytest
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import p2_006_apt_bundle as b

@pytest.fixture(autouse=True)
def isolated_linux_temp_on_windows(tmp_path, monkeypatch):
    # Keep the production Ubuntu /tmp contract; isolate Linux-path fixtures on Windows.
    if os.name == "nt":
        original = b.tempfile.TemporaryDirectory
        original_mkdtemp = b.tempfile.mkdtemp
        def temporary_directory(*args, **kwargs):
            if kwargs.get("dir") == "/tmp":
                kwargs["dir"] = tmp_path
            return original(*args, **kwargs)
        def mkdtemp(*args, **kwargs):
            if kwargs.get("dir") == "/tmp":
                kwargs["dir"] = tmp_path
            return original_mkdtemp(*args, **kwargs)
        monkeypatch.setattr(b.tempfile, "TemporaryDirectory", temporary_directory)
        monkeypatch.setattr(b.tempfile, "mkdtemp", mkdtemp)

@pytest.fixture
def bundle(tmp_path):
    root=tmp_path/"data";root.mkdir();(root/"meta").mkdir();(root/"archives").mkdir()
    name="fixture_1_amd64.deb";data=b"synthetic-not-a-real-deb";h=hashlib.sha256(data).hexdigest()
    url=f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/f/fixture/{name}"
    plan={name:[url,len(data),h]};anchors={}
    record=f"Package: fixture\nVersion: 1\nArchitecture: amd64\nFilename: pool/main/f/fixture/{name}\nSize: {len(data)}\nSHA256: {h}\n\n".encode()
    for suite in b.SUITES:
        release=f"Suite: {suite}\nCodename: noble\nSHA256:\n"
        for comp in b.COMPONENTS:
            raw=record if comp=="main" else b""
            (root/"meta"/f"{suite}-{comp}.Packages.gz").write_bytes(gzip.compress(raw))
            release+=f" {hashlib.sha256(raw).hexdigest()} {len(raw)} {comp}/binary-amd64/Packages\n"
        f=root/"meta"/f"{suite}.InRelease";f.write_text(release);anchors[suite]=b.digest(f)
    (root/"archives"/name).write_bytes(data)
    m={"schema":1,"snapshot":b.normal.SNAPSHOT,"ubuntu":"24.04","architecture":"amd64","definition_sha256":b.digest(b.DEFINITION),"archives":plan}
    (root/"manifest.json").write_text(json.dumps(m))
    return root,anchors,m

def verify(fixture,**kw):
    root,anchors,_=fixture
    return b.verify(root,anchors=anchors,verifier=lambda _:None,**kw)

def test_complete_authenticated_synthetic_bundle(bundle,tmp_path):
    m=verify(bundle,lists=tmp_path/"lists")
    assert len(m['archives'])==1 and len(list((tmp_path/"lists").iterdir()))==9

@pytest.mark.parametrize('kind',['signature','snapshot','pins','schema','platform','index','archive','missing','extra','partial','arch_alias','version_alias','metadata'])
def test_tamper_and_mismatch_fail_closed(bundle,kind):
    root,anchors,m=bundle
    if kind=='signature':
        with pytest.raises(b.BundleError):b.verify(root,anchors=anchors,verifier=lambda _:b.require(False,'bad signature'))
        return
    if kind=='snapshot':m['snapshot']='20261010T000000Z'
    elif kind=='pins':m['definition_sha256']='0'*64
    elif kind=='schema':m['schema']=2
    elif kind=='platform':m['architecture']='arm64'
    elif kind=='index':(root/'meta/noble-main.Packages.gz').write_bytes(gzip.compress(b'changed\n'))
    elif kind=='archive':next((root/'archives').iterdir()).write_bytes(b'bad')
    elif kind=='missing':next((root/'archives').iterdir()).unlink()
    elif kind=='extra':(root/'archives/extra_1_amd64.deb').write_bytes(b'extra')
    elif kind=='partial':(root/'archives/fixture_1_amd64.deb.part').write_bytes(b'partial')
    elif kind in ('arch_alias','version_alias'):
        old=next(iter(m['archives']));new=old.replace('amd64','arm64') if kind=='arch_alias' else old.replace('_1_','_2_')
        m['archives'][new]=m['archives'].pop(old);(root/'archives'/old).rename(root/'archives'/new)
    elif kind=='metadata':(root/'meta/noble.InRelease').write_text('wrong snapshot signed elsewhere')
    (root/'manifest.json').write_text(json.dumps(m))
    with pytest.raises((b.BundleError,OSError,ValueError)):verify(bundle)

def test_unknown_origin_and_traversal_plan_rejected(bundle):
    root,_,m=bundle;m['archives'][next(iter(m['archives']))][0]='https://evil.invalid/file.deb'
    (root/'manifest.json').write_text(json.dumps(m))
    with pytest.raises(b.normal.AcquisitionError):verify(bundle)

@pytest.mark.parametrize('member_type',[tarfile.SYMTYPE,tarfile.LNKTYPE,tarfile.FIFOTYPE,tarfile.CHRTYPE])
def test_unsafe_tar_objects_rejected(tmp_path,member_type):
    f=tmp_path/'bundle.tar.gz'
    with tarfile.open(f,'w:gz') as t:
        info=tarfile.TarInfo('archives/test_1_amd64.deb');info.type=member_type;info.linkname='outside';t.addfile(info)
    with pytest.raises(b.BundleError):b.unpack(f,tmp_path/'out')

@pytest.mark.parametrize('name',['../outside','/absolute','meta/../escape','archives/a/b.deb','unexpected'])
def test_tar_path_rejection(tmp_path,name):
    f=tmp_path/'bundle.tar.gz'
    with tarfile.open(f,'w:gz') as t:
        x=tarfile.TarInfo(name);x.size=1;t.addfile(x,io.BytesIO(b'x'))
    with pytest.raises(b.BundleError):b.unpack(f,tmp_path/'out')

def test_valid_roundtrip_and_duplicate_rejection(bundle,tmp_path):
    root,anchors,_=bundle;f=tmp_path/'bundle.tar.gz'
    with tarfile.open(f,'w:gz') as t:
        for rel in sorted(b.tree(root)):t.add(root/rel,arcname=rel,recursive=False)
    extracted=b.unpack(f,tmp_path/'out');b.verify(extracted,anchors=anchors,verifier=lambda _:None)
    with tarfile.open(tmp_path/'duplicate.tar.gz','w:gz') as t:
        for _ in range(2):t.add(root/'manifest.json',arcname='manifest.json')
    with pytest.raises(b.BundleError):b.unpack(tmp_path/'duplicate.tar.gz',tmp_path/'dup')

def test_partial_progress_is_not_complete_and_corrupt_full_rejected(bundle,tmp_path):
    _,_,m=bundle;root=tmp_path/'staging';root.mkdir();name=next(iter(m['archives']))
    (root/(name+'.part')).write_bytes(b'partial');assert b.progress(root,m['archives'])==(0,0,7)
    (root/name).write_bytes(b'corrupt')
    with pytest.raises(b.BundleError):b.progress(root,m['archives'])

def test_seed_budget_total_and_job_reserve():
    ticks=[0.]
    class Job:
        def remaining(self):return 2700-ticks[0]
    budget=b.SeedBudget(clock=lambda:ticks[0],job=Job());assert budget.limit()==300
    ticks[0]=2000;assert budget.limit()==100
    ticks[0]=2096
    with pytest.raises(b.BundleError):budget.limit()

def test_workflow_requires_acceptance_and_no_cache_publication():
    s=(HERE.parents[1]/'.github/workflows/ci.yml').read_text()
    assert '  apt-bootstrap:' in s and 'timeout-minutes: 45' in s
    assert 'needs: apt-bootstrap' in s and 'if: ${{ always() }}' in s
    assert 'Producer and artifact must succeed' in s and 'actions/cache/save' not in s
    assert 'restore-keys:' not in s and 'pull_request_target' not in s
    assert 'actions: read' in s and 'timeout-minutes: 40' in s
    assert "artifact_id=" not in s # IDs travel only via needs outputs/arguments.
    for gate in ['Run offline backend regression','Reproduce both public patent reference measurements','Verify DEP-001 full and production security graphs','Run synthetic browser E2E','Verify isolated fixed UIUX-003 compatibility without changing PR 104','Run Render synthetic demo browser E2E']:
        assert gate in s

def test_artifact_rejects_wrong_id_before_network(monkeypatch,tmp_path):
    monkeypatch.setattr(b,'context',lambda:(b.REPOSITORY,42,1,'a'*40))
    with pytest.raises(b.BundleError):b.download_artifact('latest','0'*64,'0'*64,tmp_path)

def test_artifact_metadata_identity_and_zip_digest(monkeypatch,tmp_path):
    monkeypatch.setattr(b,'context',lambda:(b.REPOSITORY,42,1,'a'*40));monkeypatch.setenv('GH_TOKEN','SYNTHETIC_NOT_A_TOKEN')
    class Response(io.BytesIO):
        def __enter__(self):return self
        def __exit__(self,*a):self.close()
    class Client:
        def open(self,request,timeout):
            return Response(json.dumps({'id':7,'expired':False,'digest':'sha256:'+'f'*64,'workflow_run':{'id':999,'head_sha':'b'*40}}).encode())
    with pytest.raises(b.BundleError):b.download_artifact('7','f'*64,'e'*64,tmp_path,opener=Client())

def test_transport_partial_range_and_http200_restart(bundle,tmp_path,monkeypatch):
    _,_,m=bundle;name=next(iter(m['archives']));data=b'synthetic-not-a-real-deb';root=tmp_path/'fetch';root.mkdir();(root/(name+'.part')).write_bytes(data[:5])
    class Response(io.BytesIO):
        status=206
        headers={'Content-Range':f'bytes 5-{len(data)-1}/{len(data)}','Content-Length':str(len(data)-5)}
        def __enter__(self):return self
        def __exit__(self,*a):self.close()
        def geturl(self):return m['archives'][name][0]
        def read1(self,n):return self.read(n)
    class Client:
        def open(self,request,timeout):assert request.headers['Range']=='bytes=5-';return Response(data[5:])
    monkeypatch.setattr(b.urllib.request,'build_opener',lambda *a:Client())
    assert b.fetch(m['archives'],root)==0 and (root/name).read_bytes()==data


@pytest.mark.parametrize('bad',['digest','run','head','name','inner'])
def test_full_artifact_binding_failures_and_valid_transfer(tmp_path,monkeypatch,bad):
    monkeypatch.setattr(b,'context',lambda:(b.REPOSITORY,42,1,'a'*40));monkeypatch.setenv('GH_TOKEN','SYNTHETIC_ONLY')
    content=b'fake-bundle-for-transport-only';buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:z.writestr('bundle.tar.gz',content)
    blob=buf.getvalue();h=hashlib.sha256(blob).hexdigest();inner=hashlib.sha256(content).hexdigest()
    meta={'id':7,'expired':False,'digest':'sha256:'+h,'size_in_bytes':len(blob),'name':'p2-006-apt-42-1','workflow_run':{'id':42,'head_sha':'a'*40}}
    if bad=='run':meta['workflow_run']['id']=43
    if bad=='head':meta['workflow_run']['head_sha']='b'*40
    if bad=='name':meta['name']='latest'
    class Response(io.BytesIO):
        def __enter__(self):return self
        def __exit__(self,*a):self.close()
    class Client:
        def __init__(self):self.calls=0
        def open(self,req,timeout):
            self.calls+=1
            if self.calls==1:return Response(json.dumps(meta).encode())
            if self.calls==2:raise b.urllib.error.HTTPError(req.full_url,302,'',{'Location':'https://test.blob.core.windows.net/object'},None)
            assert 'Authorization' not in req.headers
            return Response(blob+b'changed' if bad=='digest' else blob)
    with pytest.raises(b.BundleError):b.download_artifact('7',h,'0'*64 if bad=='inner' else inner,tmp_path/'out',opener=Client())
    # Valid transport independently checks ZIP bytes/CRC and inner bytes.
    bad='none';meta['workflow_run']={'id':42,'head_sha':'a'*40};meta['name']='p2-006-apt-42-1'
    b.download_artifact('7',h,inner,tmp_path/'valid',opener=Client())
    assert (tmp_path/'valid/bundle.tar.gz').read_bytes()==content


def test_corrupt_cache_does_not_reseed(tmp_path,monkeypatch):
    out=tmp_path/'cache';out.mkdir();(out/'bundle.tar.gz').write_bytes(b'corrupt')
    monkeypatch.setattr(b,'context',lambda:None)
    monkeypatch.setattr(b,'SeedBudget',lambda:pytest.fail('corrupt cache reseeded'))
    with pytest.raises((b.BundleError,tarfile.TarError)):b.produce(out)


def test_clean_cache_miss_uses_seed_budget(tmp_path,monkeypatch):
    monkeypatch.setattr(b,'context',lambda:None)
    def budget():raise b.BundleError('budget reached;no network')
    monkeypatch.setattr(b,'SeedBudget',budget)
    with pytest.raises(b.BundleError,match='budget reached'):b.produce(tmp_path/'cache')


def test_cached_valid_bundle_verified_without_network(bundle,tmp_path,monkeypatch):
    root,anchors,_=bundle;out=tmp_path/'cache';out.mkdir()
    with tarfile.open(out/'bundle.tar.gz','w:gz') as t:
        for rel in sorted(b.tree(root)):t.add(root/rel,arcname=rel,recursive=False)
    original=b.verify;monkeypatch.setattr(b,'verify',lambda root:original(root,anchors=anchors,verifier=lambda _:None))
    monkeypatch.setattr(b,'context',lambda:None);monkeypatch.setattr(b,'SeedBudget',lambda:pytest.fail('warm bundle seeded'))
    calls=[];monkeypatch.setattr(b,'install',lambda path,seed:calls.append(seed))
    class Job:
        def remaining(self):return 1000
    monkeypatch.setattr(b.normal,'_ci_job_budget',lambda **kw:Job())
    monkeypatch.setenv('GITHUB_OUTPUT',str(tmp_path/'outputs'));b.produce(out)
    assert calls==[True] and 'bundle_sha256=' in (tmp_path/'outputs').read_text()


def test_signature_command_uses_only_os_keyring(tmp_path,monkeypatch):
    calls=[]
    def run(args,**kw):calls.append(args);return subprocess.CompletedProcess(args,1,b'',b'bad signature')
    monkeypatch.setattr(b.subprocess,'run',run)
    with pytest.raises(b.BundleError):b.signature(tmp_path/'metadata')
    assert calls[0][1:3]==['--keyring','/usr/share/keyrings/ubuntu-archive-keyring.gpg']


def test_invalid_range_and_wrong_content_length_rejected(bundle,tmp_path,monkeypatch):
    _,_,m=bundle;name=next(iter(m['archives']));root=tmp_path/'parts';root.mkdir();(root/(name+'.part')).write_bytes(b'first')
    class Response(io.BytesIO):
        status=206
        headers={'Content-Range':'bytes 0-99/100','Content-Length':'100'}
        def __enter__(self):return self
        def __exit__(self,*args):self.close()
        def geturl(self):return m['archives'][name][0]
    class Client:
        def open(self,*a,**kw):return Response(b'bad')
    monkeypatch.setattr(b.urllib.request,'build_opener',lambda *a:Client())
    with pytest.raises(b.BundleError,match='range'):b.fetch(m['archives'],root)
    assert not (root/name).exists()


@pytest.mark.parametrize("seed", [False, True])
def test_offline_install_uses_current_plan_and_preserves_environment_gate(bundle, tmp_path, monkeypatch, seed):
    root, anchors, m = bundle
    f = tmp_path / 'restore.tar.gz'
    with tarfile.open(f, 'w:gz') as t:
        for rel in sorted(b.tree(root)):
            t.add(root / rel, arcname=rel, recursive=False)
    original = b.verify
    monkeypatch.setattr(b, 'verify', lambda root, **kw: original(root, anchors=anchors, verifier=lambda _: None, **kw))
    calls = []
    def run(args, **kw):
        calls.append(args)
        if args[:2] == ['sudo', 'install']:
            Path(args[-1]).mkdir()
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(b.subprocess, 'run', run)
    def resolve(qa, lists, cache):
        assert not any(p.suffix == '.deb' for p in cache.iterdir())
        return {k: tuple(v) for k, v in m['archives'].items()}
    monkeypatch.setattr(b, 'resolve', resolve)
    def normal_install(qa, lists, cache, packages, **kw):
        assert kw['verified_plan'] == {k: tuple(v) for k, v in m['archives'].items()}
        b.normal.check_cache(cache, kw['verified_plan'], complete=True)
        calls.append(['verified_consumer'])
    monkeypatch.setattr(b.normal, 'acquire_and_install', normal_install)
    b.install(f, seed=seed)
    if seed:
        assert any('--no-download' in args for args in calls)
        assert any(str(args[-1]).endswith('verify_p2_006_qa_environment.py') for args in calls)
        assert not any(args == ['verified_consumer'] for args in calls)
    else:
        assert ['verified_consumer'] in calls


def test_missing_current_consumer_archive_stops_before_install(bundle, tmp_path, monkeypatch):
    root, anchors, m = bundle
    f = tmp_path / 'missing.tar.gz'
    with tarfile.open(f, 'w:gz') as t:
        for rel in sorted(b.tree(root)):
            t.add(root / rel, arcname=rel, recursive=False)
    original = b.verify
    monkeypatch.setattr(b, 'verify', lambda root, **kw: original(root, anchors=anchors, verifier=lambda _: None, **kw))
    def run(args, **kw):
        assert args[:2] == ['sudo', 'install']
        Path(args[-1]).mkdir()
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(b.subprocess, 'run', run)
    monkeypatch.setattr(b, 'resolve', lambda *a: {'absent_1_amd64.deb': ('https://snapshot.ubuntu.com/missing', 1, '0'*64)})
    monkeypatch.setattr(b.normal, 'acquire_and_install', lambda *a, **kw: pytest.fail('missing package reached installation'))
    with pytest.raises(b.BundleError, match='Missing required consumer archive'):
        b.install(f)


def test_isolated_tempdir_defers_apt_permission_cleanup_without_chmod_or_leak(tmp_path, monkeypatch, capsys):
    import errno as _errno
    orig_rmtree = b.shutil.rmtree
    def fake_rmtree(path, *args, **kwargs):
        onexc = kwargs.get("onexc")
        assert onexc is not None
        # Simulate Linux _apt 0700 partial dir raising EACCES during rmtree without invoking chmod
        (Path(path) / "removable.txt").unlink()
        onexc(os.scandir, str(Path(path) / "partial"), PermissionError(_errno.EACCES, "Permission denied", str(Path(path) / "partial")))
    monkeypatch.setattr(b.shutil, "rmtree", fake_rmtree)
    monkeypatch.setattr(os, "chmod", lambda *a, **kw: pytest.fail("cleanup must not call chmod"))
    with b._isolated_tempdir("p2-006-test.", dir=str(tmp_path), best_effort_cleanup=True) as d:
        (d / "removable.txt").write_text("ok")
        (d / "partial").mkdir()
    assert not (d / "removable.txt").exists()
    out = capsys.readouterr().out
    events = [json.loads(line.split("P2-006_BUNDLE ", 1)[1]) for line in out.splitlines() if line.startswith("P2-006_BUNDLE ")]
    assert any(e["stage"] == "cleanup_deferred" and e["errno"] == _errno.EACCES and e["skipped_entries"] == 1 for e in events)
    assert str(d) not in out
    orig_rmtree(d, ignore_errors=True)


@pytest.mark.parametrize("best_effort", [True, False])
def test_isolated_tempdir_preserves_primary_bundle_error_when_cleanup_fails(tmp_path, monkeypatch, best_effort):
    import errno as _errno
    orig_rmtree = b.shutil.rmtree
    def fake_rmtree(path, *args, **kwargs):
        onexc = kwargs.get("onexc")
        assert onexc is not None
        onexc(os.scandir, str(Path(path) / "partial"), PermissionError(_errno.EPERM, "Operation not permitted", str(Path(path) / "partial")))
    monkeypatch.setattr(b.shutil, "rmtree", fake_rmtree)
    created = []
    with pytest.raises(b.BundleError, match="Primary verification error"):
        with b._isolated_tempdir("p2-006-mask.", dir=str(tmp_path), best_effort_cleanup=best_effort) as d:
            created.append(d)
            raise b.BundleError("Primary verification error")
    orig_rmtree(created[0], ignore_errors=True)


def test_main_failure_reports_sanitized_stage_and_errno_without_path_leak(tmp_path, monkeypatch, capsys):
    import errno as _errno
    secret_path = str(tmp_path / "sensitive-runner-path" / "partial")
    def fail_produce(_out):
        b._stage("seed_verify")
        raise PermissionError(_errno.EACCES, "Permission denied", secret_path)
    monkeypatch.setattr(b, "produce", fail_produce)
    monkeypatch.setattr(b.sys, "argv", ["p2_006_apt_bundle.py", "produce", str(tmp_path / "out")])
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "gh_out"))
    assert b.main() == 65
    assert not (tmp_path / "gh_out").exists()
    out = capsys.readouterr().out
    assert secret_path not in out
    events = [json.loads(line.split("P2-006_BUNDLE ", 1)[1]) for line in out.splitlines() if line.startswith("P2-006_BUNDLE ")]
    assert events[-1] == {
        "disposition": "FAIL_CLOSED",
        "errno": _errno.EACCES,
        "error_type": "PermissionError",
        "failed_stage": "seed_verify",
        "reason": "DETAIL_WITHHELD",
        "schema": 1,
        "stage": "failure",
    }


def test_main_preserves_primary_bundle_error_over_cleanup_permission_error(tmp_path, monkeypatch, capsys):
    import errno as _errno
    orig_rmtree = b.shutil.rmtree
    created = []
    def fake_rmtree(path, *args, **kwargs):
        onexc = kwargs.get("onexc")
        assert onexc is not None
        onexc(os.scandir, str(Path(path) / "partial"), PermissionError(_errno.EPERM, "Operation not permitted"))
    monkeypatch.setattr(b.shutil, "rmtree", fake_rmtree)
    def fail_produce(_out):
        with b._isolated_tempdir("p2-006-seed.", dir=str(tmp_path), best_effort_cleanup=True) as d:
            created.append(d)
            b._stage("seed_verify")
            raise b.BundleError("Archive integrity rejected")
    monkeypatch.setattr(b, "produce", fail_produce)
    monkeypatch.setattr(b.sys, "argv", ["p2_006_apt_bundle.py", "produce", str(tmp_path / "out")])
    assert b.main() == 65
    out = capsys.readouterr().out
    events = [json.loads(line.split("P2-006_BUNDLE ", 1)[1]) for line in out.splitlines() if line.startswith("P2-006_BUNDLE ")]
    assert events[-1]["failed_stage"] == "seed_verify"
    assert events[-1]["error_type"] == "BundleError"
    assert events[-1]["reason"] == "Archive integrity rejected"
    assert events[-1]["errno"] is None
    orig_rmtree(created[0], ignore_errors=True)


def _make_seed_fixture(tmp_path):
    d1, d2 = b"synthetic-archive-one", b"synthetic-archive-two-longer"
    n1, n2 = "pkgone_1_amd64.deb", "pkgtwo_2_amd64.deb"
    h1, h2 = hashlib.sha256(d1).hexdigest(), hashlib.sha256(d2).hexdigest()
    plan = {
        n1: (f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/p/pkgone/{n1}", len(d1), h1),
        n2: (f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/p/pkgtwo/{n2}", len(d2), h2),
    }
    planfile = tmp_path / "plan.json"
    planfile.write_text(json.dumps(plan))
    staging = tmp_path / "staging"
    staging.mkdir()
    return plan, planfile, staging, [(n1, d1), (n2, d2)]


def _fake_budget(start=0.0, job_total=2700.0):
    ticks = [start]
    class Job:
        def remaining(self):
            return job_total - ticks[0]
    return b.SeedBudget(clock=lambda: ticks[0], job=Job()), ticks


def _bundle_events(capsys):
    out = capsys.readouterr().out
    return [json.loads(line.split("P2-006_BUNDLE ", 1)[1]) for line in out.splitlines() if line.startswith("P2-006_BUNDLE ")], out


def test_seed_http_502_500_502_does_not_abort_at_two_stalls_and_uses_30_60_120_backoff(tmp_path, capsys):
    plan, planfile, staging, files = _make_seed_fixture(tmp_path)
    budget, ticks = _fake_budget()
    sleeps = []
    calls = [0]
    def run_cmd(args, limit, **kw):
        calls[0] += 1
        ticks[0] += 1.0
        if calls[0] == 1:
            (staging / files[0][0]).write_bytes(files[0][1])
            return subprocess.CompletedProcess(args, 75, "", "")
        if calls[0] in (2, 3):
            return subprocess.CompletedProcess(args, 75, "", "")
        # Pass 4 recovers and completes the second archive while retaining the first
        assert (staging / files[0][0]).read_bytes() == files[0][1]
        (staging / files[1][0]).write_bytes(files[1][1])
        return subprocess.CompletedProcess(args, 0, "", "")
    def fake_sleep(s):
        sleeps.append(s)
        ticks[0] += s
    b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=fake_sleep)
    assert calls[0] == 4
    assert sleeps == [30, 60, 120]
    events, _ = _bundle_events(capsys)
    prog = [e for e in events if e["stage"] == "seed_progress"]
    assert [e["consecutive_http_failures"] for e in prog] == [1, 2, 3, 0]
    assert [e["backoff_seconds"] for e in prog] == [30, 60, 120, 0]
    assert prog[-1]["stall_disposition"] == "COMPLETE"
    assert (staging / files[0][0]).read_bytes() == files[0][1]
    assert (staging / files[1][0]).read_bytes() == files[1][1]


def test_seed_fourth_consecutive_transient_http_failure_stops(tmp_path, capsys):
    plan, planfile, staging, files = _make_seed_fixture(tmp_path)
    budget, ticks = _fake_budget()
    sleeps = []
    def run_cmd(args, limit, **kw):
        ticks[0] += 1.0
        return subprocess.CompletedProcess(args, 75, "", "")
    def fake_sleep(s):
        sleeps.append(s)
        ticks[0] += s
    with pytest.raises(b.BundleError, match="transient HTTP 5xx limit"):
        b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=fake_sleep)
    assert sleeps == [30, 60, 120]
    events, _ = _bundle_events(capsys)
    prog = [e for e in events if e["stage"] == "seed_progress"]
    assert len(prog) == 4
    assert prog[-1]["consecutive_http_failures"] == 4
    assert prog[-1]["stall_disposition"] == "HTTP_5XX_LIMIT_REACHED"


def test_seed_recovery_resets_http_counter_and_exit_124_not_classified_as_http5xx(tmp_path, capsys):
    plan, planfile, staging, files = _make_seed_fixture(tmp_path)
    budget, ticks = _fake_budget()
    sleeps = []
    seq = [75, 75, 124, 75, 0]
    idx = [0]
    def run_cmd(args, limit, **kw):
        code = seq[idx[0]]
        idx[0] += 1
        ticks[0] += 1.0
        if idx[0] == 3:  # exit 124 with partial progress resets HTTP counter
            (staging / (files[0][0] + ".part")).write_bytes(files[0][1][:5])
        elif idx[0] == 5:
            (staging / (files[0][0] + ".part")).unlink()
            (staging / files[0][0]).write_bytes(files[0][1])
            (staging / files[1][0]).write_bytes(files[1][1])
        return subprocess.CompletedProcess(args, code, "", "")
    def fake_sleep(s):
        sleeps.append(s)
        ticks[0] += s
    b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=fake_sleep)
    assert sleeps == [30, 60, 10, 30]
    events, _ = _bundle_events(capsys)
    prog = [e for e in events if e["stage"] == "seed_progress"]
    assert prog[2]["classification"] == "WRAPPER_TIMEOUT_124"
    assert prog[2]["consecutive_http_failures"] == 0
    assert prog[3]["consecutive_http_failures"] == 1
    assert prog[3]["backoff_seconds"] == 30


def test_seed_eight_pass_global_cap_not_reset(tmp_path, capsys):
    plan, planfile, staging, files = _make_seed_fixture(tmp_path)
    budget, ticks = _fake_budget()
    sleeps = []
    calls = [0]
    def run_cmd(args, limit, **kw):
        calls[0] += 1
        ticks[0] += 1.0
        # 1 byte of partial progress per pass to avoid non-HTTP stall while never finishing
        (staging / (files[0][0] + ".part")).write_bytes(files[0][1][:calls[0]])
        return subprocess.CompletedProcess(args, 124, "", "")
    def fake_sleep(s):
        sleeps.append(s)
        ticks[0] += s
    with pytest.raises(b.BundleError, match="Seed pass budget exhausted"):
        b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=fake_sleep)
    assert calls[0] == 8
    assert len(sleeps) == 7
    events, _ = _bundle_events(capsys)
    assert events[-1]["stall_disposition"] == "PASS_BUDGET_EXHAUSTED"


@pytest.mark.parametrize("kind", ["acq_deadline", "job_budget"])
def test_seed_insufficient_budget_prevents_backoff_sleep(tmp_path, capsys, kind):
    plan, planfile, staging, _ = _make_seed_fixture(tmp_path)
    # acq_deadline: remaining = 34s <= 30 + 5; job_budget: job remaining = 634s -> avail = 34s <= 35s
    budget, ticks = _fake_budget(start=2066.0 if kind == "acq_deadline" else 0.0, job_total=2700.0 if kind == "acq_deadline" else 634.0)
    if kind == "acq_deadline":
        budget.deadline = 2100.0
    sleeps = []
    def run_cmd(args, limit, **kw):
        return subprocess.CompletedProcess(args, 75, "", "")
    with pytest.raises(b.BundleError, match="Insufficient seed backoff budget"):
        b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=lambda s: sleeps.append(s))
    assert sleeps == []
    events, _ = _bundle_events(capsys)
    assert events[-1]["stall_disposition"] == "INSUFFICIENT_BACKOFF_BUDGET"


def test_seed_non_http_no_progress_stalls_after_two_passes(tmp_path, capsys):
    plan, planfile, staging, _ = _make_seed_fixture(tmp_path)
    budget, ticks = _fake_budget()
    sleeps = []
    calls = [0]
    def run_cmd(args, limit, **kw):
        calls[0] += 1
        ticks[0] += 1.0
        return subprocess.CompletedProcess(args, 124, "", "")
    def fake_sleep(s):
        sleeps.append(s)
        ticks[0] += s
    with pytest.raises(b.BundleError, match="Seed stalled twice"):
        b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=fake_sleep)
    assert calls[0] == 2
    assert sleeps == [10]
    events, _ = _bundle_events(capsys)
    assert events[-1]["stall_disposition"] == "NON_HTTP_STALLED_TWICE"


@pytest.mark.parametrize("code", [65, 1, 2])
def test_seed_permanent_or_unclassified_errors_fail_closed_without_retry(tmp_path, capsys, code):
    plan, planfile, staging, _ = _make_seed_fixture(tmp_path)
    budget, _ = _fake_budget()
    sleeps = []
    calls = [0]
    def run_cmd(args, limit, **kw):
        calls[0] += 1
        return subprocess.CompletedProcess(args, code, "", "")
    with pytest.raises(b.BundleError, match="Seed permanent/integrity/transport rejection"):
        b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=lambda s: sleeps.append(s))
    assert calls[0] == 1
    assert sleeps == []
    events, _ = _bundle_events(capsys)
    assert events[-1]["stall_disposition"] == "FAIL_CLOSED_NON_RETRYABLE"


def test_seed_corrupt_staged_archive_fails_closed_immediately(tmp_path):
    plan, planfile, staging, files = _make_seed_fixture(tmp_path)
    budget, _ = _fake_budget()
    def run_cmd(args, limit, **kw):
        (staging / files[0][0]).write_bytes(b"corrupted-same-length"[:len(files[0][1])])
        return subprocess.CompletedProcess(args, 75, "", "")
    with pytest.raises(b.BundleError, match="Seed archive integrity failed"):
        b.seed_download_loop(plan, planfile, staging, budget, run_command=run_cmd, sleeper=lambda _: pytest.fail("retried corrupt archive"))


def test_failed_seed_http_limit_does_not_publish_artifact_or_call_install(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(b, "install", lambda *a, **kw: pytest.fail("failed seed must not install"))
    def fail_produce(_out):
        b._stage("seed_download")
        raise b.BundleError("Seed transient HTTP 5xx limit reached")
    monkeypatch.setattr(b, "produce", fail_produce)
    monkeypatch.setattr(b.sys, "argv", ["p2_006_apt_bundle.py", "produce", str(tmp_path / "out")])
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "gh_out"))
    assert b.main() == 65
    assert not (tmp_path / "gh_out").exists()
    events, _ = _bundle_events(capsys)
    assert events[-1]["failed_stage"] == "seed_download"
    assert events[-1]["reason"] == "Seed transient HTTP 5xx limit reached"


def test_normal_acceptance_acquisition_policy_remains_unchanged():
    assert b.normal.BUDGET_SECONDS == 480
    assert b.normal.ATTEMPT_SECONDS == 300
    assert b.normal.BACKOFF == (2, 5)
    assert b.SEED_JOB_SECONDS == 2700
    assert b.SEED_SECONDS == 2100
    assert b.SEED_MAX_PASSES == 8
    assert b.SEED_HTTP_BACKOFF == (30, 60, 120)
    assert b.SEED_MAX_CONSECUTIVE_HTTP_FAILURES == 4


def _parse_raw(raw_bytes, *, suite="noble", component="universe"):
    expected = (len(raw_bytes), hashlib.sha256(raw_bytes).hexdigest())
    return list(b.records(io.BytesIO(raw_bytes), expected, suite=suite, component=component))


def test_deb822_valid_syntax_variants_and_real_empty_header_stanza():
    # Reproduces real Ubuntu 24.04 noble/universe line 38611 ('X-Cargo-Built-Using:\n')
    # plus colon-space, colon-no-space, horizontal whitespace, multiline continuation,
    # unknown valid field names, and multi-record boundaries.
    h1 = "a" * 64
    h2 = "b" * 64
    raw = (
        f"Package: sample-rust-tool\n"
        f"Version:1.0-1\n"
        f"Architecture: \t amd64 \t\n"
        f"Filename: pool/universe/s/sample-rust-tool/sample-rust-tool_1.0-1_amd64.deb\n"
        f"Size: 123\n"
        f"SHA256: {h1}\n"
        f"X-Cargo-Built-Using:\n"
        f"X-Custom-Header: \t \n"
        f"Description:\n"
        f" First continuation line\n"
        f"\tSecond tab continuation line\n"
        f"\n"
        f"package: second-pkg\n"
        f"version: 2.0\n"
        f"architecture: all\n"
        f"filename: pool/universe/s/second-pkg/second-pkg_2.0_all.deb\n"
        f"size: 456\n"
        f"sha256: {h2}\n"
    ).encode("utf-8")
    recs = _parse_raw(raw)
    assert len(recs) == 2
    assert recs[0]["package"] == "sample-rust-tool"
    assert recs[0]["version"] == "1.0-1"
    assert recs[0]["architecture"] == "amd64"
    assert recs[0]["x-cargo-built-using"] == ""
    assert recs[0]["x-custom-header"] == ""
    assert recs[0]["description"] == ""
    assert recs[1]["package"] == "second-pkg"
    assert recs[1]["sha256"] == h2


@pytest.mark.parametrize("bad_raw,expected_cat", [
    (b"-BadField: 1\n", "INVALID_FIELD_NAME"),
    (b"#CommentField: 1\n", "INVALID_FIELD_NAME"),
    (b"Bad Space: 1\n", "INVALID_FIELD_NAME"),
    (b": missing-name\n", "INVALID_FIELD_NAME"),
    (b"NoColonLine\n", "MISSING_COLON"),
    (b"Package: a\nPackage: b\n", "DUPLICATE_FIELD_NAME"),
    (b"Package: a\npackage: b\n", "DUPLICATE_FIELD_NAME"),
    (b" orphan continuation line\nPackage: a\n", "ORPHAN_CONTINUATION"),
    (b"\torphan tab continuation\n", "ORPHAN_CONTINUATION"),
    (b"Package:\n", "EMPTY_AUTH_FIELD"),
    (b"Version:   \t \n", "EMPTY_AUTH_FIELD"),
    (b"Architecture:\n", "EMPTY_AUTH_FIELD"),
    (b"Filename:\n", "EMPTY_AUTH_FIELD"),
    (b"Size:\n", "EMPTY_AUTH_FIELD"),
    (b"SHA256:\n", "EMPTY_AUTH_FIELD"),
    (b"Package: a\n continued-pkg\n", "MULTILINE_AUTH_FIELD"),
    (b"Version: 1\n continued-ver\n", "MULTILINE_AUTH_FIELD"),
    (b"Architecture: amd64\n extra\n", "MULTILINE_AUTH_FIELD"),
    (b"Filename: pool/main/a/a.deb\n extra\n", "MULTILINE_AUTH_FIELD"),
    (b"Size: 10\n 20\n", "MULTILINE_AUTH_FIELD"),
    (b"SHA256: " + b"a" * 64 + b"\n extra\n", "MULTILINE_AUTH_FIELD"),
    (b"Package: \xff\xfe\n", "INVALID_UTF8"),
    (b"Description: ok\n \xff\xfe\n", "INVALID_UTF8"),
])
def test_deb822_malformed_ambiguous_and_invalid_inputs_rejected_with_sanitized_diagnostics(bad_raw, expected_cat, capsys):
    expected = (len(bad_raw), hashlib.sha256(bad_raw).hexdigest())
    with pytest.raises(b.BundleError, match="Malformed package record"):
        list(b.records(io.BytesIO(bad_raw), expected, suite="noble", component="universe"))
    events, out = _bundle_events(capsys)
    assert events[-1]["stage"] == "parser_rejection"
    assert events[-1]["suite"] == "noble"
    assert events[-1]["component"] == "universe"
    assert events[-1]["category"] == expected_cat
    assert events[-1]["line_ordinal"] >= 1
    assert events[-1]["record_ordinal"] >= 1
    assert "orphan" not in out and "continued-pkg" not in out


def test_deb822_raw_byte_hash_and_size_mismatch_rejected():
    raw = b"Package: a\nVersion: 1\nArchitecture: amd64\n"
    with pytest.raises(b.BundleError, match="Authenticated index hash/size mismatch"):
        list(b.records(io.BytesIO(raw), (len(raw), "0" * 64)))
    with pytest.raises(b.BundleError, match="Index bounds exceeded"):
        list(b.records(io.BytesIO(raw), (len(raw) - 1, hashlib.sha256(raw).hexdigest())))


def _make_synthetic_metadata_corpus():
    """Build a complete synthetic 9-object corpus (3 InRelease + 6 Packages.gz) with amd64 + all records."""
    raw_by_key = {}
    gz_by_key = {}
    inrelease_by_suite = {}
    anchors = {}
    url_payloads = {}
    for suite in b.SUITES:
        sha_lines = []
        for comp in b.COMPONENTS:
            h_amd = hashlib.sha256(f"{suite}-{comp}-amd64".encode()).hexdigest()
            h_all = hashlib.sha256(f"{suite}-{comp}-all".encode()).hexdigest()
            raw = (
                f"Package: pkg-{suite}-{comp}-amd64\n"
                f"Version: 1.0-1\n"
                f"Architecture: amd64\n"
                f"Filename: pool/{comp}/p/pkg-{suite}-{comp}-amd64_1.0-1_amd64.deb\n"
                f"Size: 100\n"
                f"SHA256: {h_amd}\n"
                f"X-Cargo-Built-Using:\n"
                f"\n"
                f"Package: pkg-{suite}-{comp}-all\n"
                f"Version: 1.0-1\n"
                f"Architecture: all\n"
                f"Filename: pool/{comp}/p/pkg-{suite}-{comp}-all_1.0-1_all.deb\n"
                f"Size: 200\n"
                f"SHA256: {h_all}\n"
                f"\n"
            ).encode("utf-8")
            gz = gzip.compress(raw, mtime=0)
            raw_by_key[(suite, comp)] = raw
            gz_by_key[(suite, comp)] = gz
            sha_lines.append(f" {hashlib.sha256(raw).hexdigest()} {len(raw)} {comp}/binary-amd64/Packages")
            sha_lines.append(f" {hashlib.sha256(gz).hexdigest()} {len(gz)} {comp}/binary-amd64/Packages.gz")
            url_payloads[b._packages_gz_url(suite, comp)] = gz
        inrelease = (
            f"Origin: Ubuntu\n"
            f"Suite: {suite}\n"
            f"Codename: noble\n"
            f"SHA256:\n" + "\n".join(sha_lines) + "\n"
        ).encode("utf-8")
        inrelease_by_suite[suite] = inrelease
        anchors[suite] = hashlib.sha256(inrelease).hexdigest()
        url_payloads[b._inrelease_url(suite)] = inrelease
    return url_payloads, anchors, inrelease_by_suite, gz_by_key, raw_by_key


class _FakeMetaResponse:
    def __init__(self, url, body, *, status=200, headers=None, actual_url=None):
        self._buf = io.BytesIO(body)
        self._url = actual_url or url
        self.status = status
        hdrs = {"Content-Encoding": "identity", "Content-Length": str(len(body))}
        if headers is not None:
            hdrs.update(headers)
        self.headers = hdrs

    def geturl(self):
        return self._url

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _ScriptedMetaOpener:
    def __init__(self, url_payloads, overrides=None):
        self.url_payloads = dict(url_payloads)
        self.overrides = {k: list(v) for k, v in (overrides or {}).items()}
        self.calls = []

    def open(self, req, timeout=30):
        url = req.full_url
        self.calls.append((url, timeout))
        if url in self.overrides and self.overrides[url]:
            action = self.overrides[url].pop(0)
            if isinstance(action, BaseException):
                raise action
            if callable(action):
                return action(url)
            return action
        return _FakeMetaResponse(url, self.url_payloads[url])


def test_minimal_metadata_nine_object_success_and_exact_apt_lists(tmp_path):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    opener = _ScriptedMetaOpener(payloads)
    stage = tmp_path / "stage"; stage.mkdir()
    root = tmp_path / "data"; root.mkdir()
    lists = tmp_path / "lists"

    signed = b.fetch_metadata(stage, anchors=anchors, verifier=lambda _p: None, opener=opener)
    assert set(signed) == set(b.SUITES)
    assert len(opener.calls) == 9
    called_urls = {u for u, _ in opener.calls}
    expected_urls = {b._inrelease_url(s) for s in b.SUITES} | {b._packages_gz_url(s, c) for s in b.SUITES for c in b.COMPONENTS}
    assert called_urls == expected_urls
    assert all("Translation" not in u and "Commands" not in u for u in called_urls)
    assert {p.name for p in stage.iterdir()} == b._expected_meta_names()

    out_lists = b.materialize_authenticated_lists(stage, root, lists, anchors=anchors, verifier=lambda _p: None)
    assert out_lists == lists
    list_names = {p.name for p in lists.iterdir()}
    expected_list_names = {
        f"snapshot.ubuntu.com_ubuntu_{b.normal.SNAPSHOT}_dists_{s}_InRelease" for s in b.SUITES
    } | {
        f"snapshot.ubuntu.com_ubuntu_{b.normal.SNAPSHOT}_dists_{s}_{c}_binary-amd64_Packages" for s in b.SUITES for c in b.COMPONENTS
    }
    assert list_names == expected_list_names
    # Verify Architecture: all records are preserved in materialized binary-amd64_Packages
    sample = (lists / f"snapshot.ubuntu.com_ubuntu_{b.normal.SNAPSHOT}_dists_noble_main_binary-amd64_Packages").read_text(encoding="utf-8")
    assert "Architecture: amd64" in sample
    assert "Architecture: all" in sample


@pytest.mark.parametrize("status_code", [500, 502, 503, 504])
def test_minimal_metadata_selective_retention_and_http5xx_retry(tmp_path, status_code):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    inrel_url = b._inrelease_url("noble-updates")
    pkg_url = b._packages_gz_url("noble-security", "universe")
    overrides = {
        inrel_url: [b.urllib.error.HTTPError(inrel_url, status_code, "Transient", {}, None)],
        pkg_url: [b.urllib.error.HTTPError(pkg_url, status_code, "Transient", {}, None)],
    }
    opener = _ScriptedMetaOpener(payloads, overrides)
    sleeps = []
    stage = tmp_path / "stage"; stage.mkdir()
    b.fetch_metadata(stage, anchors=anchors, verifier=lambda _p: None, opener=opener, sleeper=sleeps.append)
    # Already verified objects (the other 7) must be fetched ONLY ONCE.
    counts = {}
    for u, _ in opener.calls:
        counts[u] = counts.get(u, 0) + 1
    assert counts[inrel_url] == 2
    assert counts[pkg_url] == 2
    for u, c in counts.items():
        if u not in (inrel_url, pkg_url):
            assert c == 1, f"Already verified object re-fetched: {u}"
    assert sleeps == [5]


@pytest.mark.parametrize("bad_code", [301, 302, 403, 404])
def test_minimal_metadata_permanent_and_redirect_http_fail_closed_no_retry(tmp_path, bad_code):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    target = b._inrelease_url("noble")
    opener = _ScriptedMetaOpener(payloads, {target: [b.urllib.error.HTTPError(target, bad_code, "Err", {}, None)]})
    stage = tmp_path / "stage"; stage.mkdir()
    with pytest.raises(b.BundleError, match=f"Metadata HTTP rejected \\({bad_code}\\)"):
        b.fetch_metadata(stage, anchors=anchors, verifier=lambda _p: None, opener=opener, sleeper=lambda _: pytest.fail("must not retry"))
    assert len(opener.calls) == 1
    assert not any(stage.iterdir())


def test_minimal_metadata_tls_and_origin_redirect_fail_closed_no_retry(tmp_path):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    target = b._inrelease_url("noble")
    stage1 = tmp_path / "s1"; stage1.mkdir()
    opener1 = _ScriptedMetaOpener(payloads, {target: [b.urllib.error.URLError(b.ssl.SSLCertVerificationError("bad cert"))]})
    with pytest.raises(b.BundleError, match="Metadata TLS verification failed"):
        b.fetch_metadata(stage1, anchors=anchors, verifier=lambda _p: None, opener=opener1, sleeper=lambda _: pytest.fail("must not retry"))

    stage2 = tmp_path / "s2"; stage2.mkdir()
    opener2 = _ScriptedMetaOpener(payloads, {target: [_FakeMetaResponse(target, payloads[target], actual_url="https://evil.example/InRelease")]})
    with pytest.raises(b.BundleError, match="Unexpected metadata origin or redirect"):
        b.fetch_metadata(stage2, anchors=anchors, verifier=lambda _p: None, opener=opener2, sleeper=lambda _: pytest.fail("must not retry"))


def test_minimal_metadata_invalid_signature_and_wrong_inrelease_anchor_fail_closed(tmp_path):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    stage1 = tmp_path / "s1"; stage1.mkdir()
    def bad_sig(_p):
        raise b.BundleError("Ubuntu signature rejected")
    with pytest.raises(b.BundleError, match="Ubuntu signature rejected"):
        b.fetch_metadata(stage1, anchors=anchors, verifier=bad_sig, opener=_ScriptedMetaOpener(payloads), sleeper=lambda _: pytest.fail("must not retry"))
    assert not any(stage1.iterdir())

    stage2 = tmp_path / "s2"; stage2.mkdir()
    bad_anchors = dict(anchors); bad_anchors["noble"] = "0" * 64
    with pytest.raises(b.BundleError, match="Wrong snapshot metadata"):
        b.fetch_metadata(stage2, anchors=bad_anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads), sleeper=lambda _: pytest.fail("must not retry"))
    assert not any(stage2.iterdir())


def test_minimal_metadata_compressed_and_raw_size_digest_and_gzip_defects_fail_closed(tmp_path):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    pkg_url = b._packages_gz_url("noble", "main")

    # Wrong compressed digest (same length)
    bad_gz = bytearray(payloads[pkg_url]); bad_gz[-1] ^= 0xFF
    stage1 = tmp_path / "s1"; stage1.mkdir()
    with pytest.raises(b.BundleError, match="Metadata digest mismatch"):
        b.fetch_metadata(stage1, anchors=anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads, {pkg_url: [_FakeMetaResponse(pkg_url, bytes(bad_gz))]}))

    # Wrong compressed Content-Length
    stage2 = tmp_path / "s2"; stage2.mkdir()
    with pytest.raises(b.BundleError, match="Metadata Content-Length mismatch"):
        b.fetch_metadata(stage2, anchors=anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads, {pkg_url: [_FakeMetaResponse(pkg_url, payloads[pkg_url], headers={"Content-Length": "999999"})]}))

    # Malformed gzip bytes matching signed compressed hash -> rejected at decompression
    malformed = b"NOT_A_VALID_GZIP_STREAM_AT_ALL"
    m_sha = hashlib.sha256(malformed).hexdigest()
    stage3 = tmp_path / "s3"; stage3.mkdir()
    # Build corpus where noble/main Packages.gz points to malformed bytes
    inrel = (
        f"Origin: Ubuntu\nSuite: noble\nCodename: noble\nSHA256:\n"
        f" {hashlib.sha256(b'Package: a\\n').hexdigest()} 11 main/binary-amd64/Packages\n"
        f" {m_sha} {len(malformed)} main/binary-amd64/Packages.gz\n"
        f" {hashlib.sha256(b'Package: b\\n').hexdigest()} 11 universe/binary-amd64/Packages\n"
        f" {hashlib.sha256(gzip.compress(b'Package: b\\n', mtime=0)).hexdigest()} {len(gzip.compress(b'Package: b\\n', mtime=0))} universe/binary-amd64/Packages.gz\n"
    ).encode("utf-8")
    p3 = dict(payloads); a3 = dict(anchors)
    p3[b._inrelease_url("noble")] = inrel; a3["noble"] = hashlib.sha256(inrel).hexdigest()
    p3[pkg_url] = malformed
    with pytest.raises(b.BundleError, match="Malformed gzip package index"):
        b.fetch_metadata(stage3, anchors=a3, verifier=lambda _p: None, opener=_ScriptedMetaOpener(p3))

    # Oversized raw expansion (decompression bomb beyond signed raw size)
    big_raw = b"Package: a\n" * 500
    big_gz = gzip.compress(big_raw, mtime=0)
    inrel4 = (
        f"Origin: Ubuntu\nSuite: noble\nCodename: noble\nSHA256:\n"
        f" {hashlib.sha256(b'Package: a\\n').hexdigest()} 11 main/binary-amd64/Packages\n"
        f" {hashlib.sha256(big_gz).hexdigest()} {len(big_gz)} main/binary-amd64/Packages.gz\n"
        f" {hashlib.sha256(b'Package: b\\n').hexdigest()} 11 universe/binary-amd64/Packages\n"
        f" {hashlib.sha256(gzip.compress(b'Package: b\\n', mtime=0)).hexdigest()} {len(gzip.compress(b'Package: b\\n', mtime=0))} universe/binary-amd64/Packages.gz\n"
    ).encode("utf-8")
    p4 = dict(payloads); a4 = dict(anchors)
    p4[b._inrelease_url("noble")] = inrel4; a4["noble"] = hashlib.sha256(inrel4).hexdigest()
    p4[pkg_url] = big_gz
    stage4 = tmp_path / "s4"; stage4.mkdir()
    with pytest.raises(b.BundleError, match="Index bounds exceeded"):
        b.fetch_metadata(stage4, anchors=a4, verifier=lambda _p: None, opener=_ScriptedMetaOpener(p4))

    # Strict Deb822 rejection inside fetch_metadata
    bad_deb = b"NoColonMalformedLine\n"
    bad_deb_gz = gzip.compress(bad_deb, mtime=0)
    inrel5 = (
        f"Origin: Ubuntu\nSuite: noble\nCodename: noble\nSHA256:\n"
        f" {hashlib.sha256(bad_deb).hexdigest()} {len(bad_deb)} main/binary-amd64/Packages\n"
        f" {hashlib.sha256(bad_deb_gz).hexdigest()} {len(bad_deb_gz)} main/binary-amd64/Packages.gz\n"
        f" {hashlib.sha256(b'Package: b\\n').hexdigest()} 11 universe/binary-amd64/Packages\n"
        f" {hashlib.sha256(gzip.compress(b'Package: b\\n', mtime=0)).hexdigest()} {len(gzip.compress(b'Package: b\\n', mtime=0))} universe/binary-amd64/Packages.gz\n"
    ).encode("utf-8")
    p5 = dict(payloads); a5 = dict(anchors)
    p5[b._inrelease_url("noble")] = inrel5; a5["noble"] = hashlib.sha256(inrel5).hexdigest()
    p5[pkg_url] = bad_deb_gz
    stage5 = tmp_path / "s5"; stage5.mkdir()
    with pytest.raises(b.BundleError, match="Malformed package record"):
        b.fetch_metadata(stage5, anchors=a5, verifier=lambda _p: None, opener=_ScriptedMetaOpener(p5))


def test_materialize_rejects_missing_or_partial_metadata_and_cleans_lists(tmp_path):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    stage = tmp_path / "stage"; stage.mkdir()
    b.fetch_metadata(stage, anchors=anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads))

    # Add unexpected .part file -> rejected before creating lists
    (stage / "noble.InRelease.part").write_bytes(b"partial")
    with pytest.raises(b.BundleError, match="Incomplete or unexpected authenticated metadata"):
        b.materialize_authenticated_lists(stage, tmp_path / "r1", tmp_path / "l1", anchors=anchors, verifier=lambda _p: None)
    assert not (tmp_path / "l1").exists()

    # Remove .part and remove one required file -> rejected
    (stage / "noble.InRelease.part").unlink()
    (stage / "noble-universe.Packages.gz").unlink()
    with pytest.raises(b.BundleError, match="Incomplete or unexpected authenticated metadata"):
        b.materialize_authenticated_lists(stage, tmp_path / "r2", tmp_path / "l2", anchors=anchors, verifier=lambda _p: None)
    assert not (tmp_path / "l2").exists()


def test_minimal_metadata_deadline_budget_and_retry_exhaustion(tmp_path):
    payloads, anchors, _, _, _ = _make_synthetic_metadata_corpus()
    # Hard 300s stage cap cannot be exceeded
    stage0 = tmp_path / "s0"; stage0.mkdir()
    with pytest.raises(b.BundleError, match="Invalid metadata stage deadline"):
        b.fetch_metadata(stage0, anchors=anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads), deadline_seconds=301)

    # Hard deadline exhaustion mid-stage
    now = [0.0]
    def tick():
        now[0] += 10.0
        return now[0]
    stage1 = tmp_path / "s1"; stage1.mkdir()
    with pytest.raises(b.BundleError, match="Metadata acquisition deadline exceeded"):
        b.fetch_metadata(stage1, anchors=anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads), clock=tick, deadline_seconds=25)

    # Consecutive transient failure limit (4 consecutive stalled passes)
    stage2 = tmp_path / "s2"; stage2.mkdir()
    sleeps = []
    # Make all 3 suites fail on every pass so made_progress is False
    all_fail = {b._inrelease_url(s): [b.urllib.error.HTTPError(b._inrelease_url(s), 503, "Unavailable", {}, None)] * 10 for s in b.SUITES}
    with pytest.raises(b.BundleError, match="Seed metadata transient failure limit reached"):
        b.fetch_metadata(stage2, anchors=anchors, verifier=lambda _p: None, opener=_ScriptedMetaOpener(payloads, all_fail), sleeper=sleeps.append)
    assert sleeps == [5, 10, 20]

    # Global SeedBudget caps metadata stage limit at <= 300 and respects job reserve
    class _FakeJob:
        def __init__(self, rem): self._rem = rem
        def remaining(self): return self._rem
    sb = b.SeedBudget(clock=lambda: 0.0, job=_FakeJob(720.0))
    assert sb.limit(b.METADATA_STAGE_SECONDS) == 120.0
    sb2 = b.SeedBudget(clock=lambda: 0.0, job=_FakeJob(2700.0))
    assert sb2.limit(b.METADATA_STAGE_SECONDS) == 300.0


def test_produce_never_admits_resolver_or_publishes_when_metadata_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "context", lambda: (b.REPOSITORY, 1, 1, "a" * 40))
    class _FakeJob:
        def remaining(self): return 2600.0
    monkeypatch.setattr(b.normal, "_ci_job_budget", lambda **kw: _FakeJob())
    monkeypatch.setattr(b, "sources", lambda qa: (qa / "sources.list").write_text("deb ..."))
    seen_cmd = []
    def fake_cmd(args, limit, **kw):
        seen_cmd.append((args, limit, kw))
        return subprocess.CompletedProcess(args, 65, "", "")
    monkeypatch.setattr(b, "command", fake_cmd)
    monkeypatch.setattr(b, "materialize_authenticated_lists", lambda *a, **kw: pytest.fail("must not materialize on failed fetch_meta"))
    monkeypatch.setattr(b, "resolve", lambda *a, **kw: pytest.fail("must not admit resolver on failed fetch_meta"))
    monkeypatch.setattr(b, "install", lambda *a, **kw: pytest.fail("must not install on failed fetch_meta"))
    out = tmp_path / "out"
    with pytest.raises(b.BundleError, match="Seed indexes incomplete"):
        b.produce(out)
    assert len(seen_cmd) == 1
    assert seen_cmd[0][0][2] == "fetch_meta"
    assert seen_cmd[0][1] == 300
    assert seen_cmd[0][2]["stage"] == "seed_indexes"
    assert not (out / "bundle.tar.gz").exists()


def _build_verify_bundle_dir(tmp_path, suite_comp_records, archives_map, archive_blobs):
    """Build a synthetic unpacked bundle directory for public b.verify() testing."""
    root = tmp_path / "bundle_root"
    (root / "meta").mkdir(parents=True)
    (root / "archives").mkdir(parents=True)
    anchors = {}
    for suite in b.SUITES:
        sha_lines = []
        for comp in b.COMPONENTS:
            raw = suite_comp_records.get((suite, comp), b"")
            gz = gzip.compress(raw, mtime=0)
            (root / "meta" / f"{suite}-{comp}.Packages.gz").write_bytes(gz)
            sha_lines.append(f" {hashlib.sha256(raw).hexdigest()} {len(raw)} {comp}/binary-amd64/Packages")
            sha_lines.append(f" {hashlib.sha256(gz).hexdigest()} {len(gz)} {comp}/binary-amd64/Packages.gz")
        inrel = (
            f"Origin: Ubuntu\nSuite: {suite}\nCodename: noble\nSHA256:\n" + "\n".join(sha_lines) + "\n"
        ).encode("utf-8")
        (root / "meta" / f"{suite}.InRelease").write_bytes(inrel)
        anchors[suite] = hashlib.sha256(inrel).hexdigest()
    for name, blob in archive_blobs.items():
        (root / "archives" / name).write_bytes(blob)
    manifest = {
        "schema": b.SCHEMA,
        "snapshot": b.normal.SNAPSHOT,
        "ubuntu": "24.04",
        "architecture": "amd64",
        "definition_sha256": b.digest(b.DEFINITION),
        "archives": archives_map,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    return root, anchors


@pytest.mark.parametrize("url_plus,alias_name", [
    ("+", "alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"),
    ("%2b", "alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"),
    ("%2B", "alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"),
    ("+", "alsa-base_1.0.25%2bdfsg-0ubuntu7_all.deb"),
    ("%2B", "alsa-base_1.0.25%2bdfsg-0ubuntu7_all.deb"),
])
def test_verify_constrained_encoded_plus_url_and_alias_join(tmp_path, url_plus, alias_name):
    blob = b"synthetic-alsa-base-deb-bytes"
    sha = hashlib.sha256(blob).hexdigest()
    rec = (
        f"Package: alsa-base\nVersion: 1.0.25+dfsg-0ubuntu7\nArchitecture: all\n"
        f"Filename: pool/main/a/alsa-driver/alsa-base_1.0.25+dfsg-0ubuntu7_all.deb\n"
        f"Size: {len(blob)}\nSHA256: {sha}\n\n"
    ).encode("utf-8")
    orig_url = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/alsa-driver/alsa-base_1.0.25{url_plus}dfsg-0ubuntu7_all.deb"
    root, anchors = _build_verify_bundle_dir(
        tmp_path,
        {("noble", "main"): rec},
        {alias_name: [orig_url, len(blob), sha]},
        {alias_name: blob},
    )
    m = b.verify(root, anchors=anchors, verifier=lambda _p: None)
    # Original transport URL and alias are preserved verbatim in manifest output
    assert m["archives"][alias_name][0] == orig_url


@pytest.mark.parametrize("alias_name,should_pass", [
    ("acpid_1%3a2.0.34-1ubuntu2_amd64.deb", True),
    ("acpid_1%3A2.0.34-1ubuntu2_amd64.deb", True),
    ("acpid_2.0.34-1ubuntu2_amd64.deb", False),
    ("acpid_2%3a2.0.34-1ubuntu2_amd64.deb", False),
    ("otherpkg_1%3a2.0.34-1ubuntu2_amd64.deb", False),
    ("acpid_1%3a2.0.34-1ubuntu2_all.deb", False),
])
def test_verify_epoch_bearing_alias_and_identity_mismatch(tmp_path, alias_name, should_pass):
    # Raw ':' epoch alias decoded identically across platforms (NTFS disallows literal ':' in filenames)
    assert b._decode_archive_alias("acpid_1:2.0.34-1ubuntu2_amd64.deb") == ("acpid", "1:2.0.34-1ubuntu2", "amd64")
    assert b._decode_archive_alias("acpid_1%3a2.0.34-1ubuntu2_amd64.deb") == ("acpid", "1:2.0.34-1ubuntu2", "amd64")
    assert b._decode_archive_alias("acpid_1%3A2.0.34-1ubuntu2_amd64.deb") == ("acpid", "1:2.0.34-1ubuntu2", "amd64")
    blob = b"synthetic-acpid-deb-bytes"
    sha = hashlib.sha256(blob).hexdigest()
    # Authentic Ubuntu behavior: pool Filename omits epoch while Version/alias retain 1:
    rec = (
        f"Package: acpid\nVersion: 1:2.0.34-1ubuntu2\nArchitecture: amd64\n"
        f"Filename: pool/main/a/acpid/acpid_2.0.34-1ubuntu2_amd64.deb\n"
        f"Size: {len(blob)}\nSHA256: {sha}\n\n"
    ).encode("utf-8")
    url = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/acpid/acpid_2.0.34-1ubuntu2_amd64.deb"
    root, anchors = _build_verify_bundle_dir(
        tmp_path,
        {("noble", "main"): rec},
        {alias_name: [url, len(blob), sha]},
        {alias_name: blob},
    )
    if should_pass:
        b.verify(root, anchors=anchors, verifier=lambda _p: None)
    else:
        with pytest.raises(b.BundleError, match="Wrong package version/architecture alias"):
            b.verify(root, anchors=anchors, verifier=lambda _p: None)


def test_verify_raw_tilde_mixed_case_fields_and_repeated_suite_acceptance(tmp_path):
    blob = b"synthetic-tilde-and-repeated-bytes"
    sha = hashlib.sha256(blob).hexdigest()
    rec = (
        f"pAcKaGe: accountsservice\nvErSiOn: 23.13.9~rc1+git-2ubuntu6.1\naRcHiTeCtUrE: amd64\n"
        f"fIlEnAmE: pool/main/a/accountsservice/accountsservice_23.13.9~rc1+git-2ubuntu6.1_amd64.deb\n"
        f"sIzE: {len(blob)}\nsHa256: {sha}\n\n"
    ).encode("utf-8")
    url = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/accountsservice/accountsservice_23.13.9~rc1%2bgit-2ubuntu6.1_amd64.deb"
    alias = "accountsservice_23.13.9~rc1+git-2ubuntu6.1_amd64.deb"
    root, anchors = _build_verify_bundle_dir(
        tmp_path,
        {("noble-updates", "main"): rec, ("noble-security", "main"): rec},
        {alias: [url, len(blob), sha]},
        {alias: blob},
    )
    b.verify(root, anchors=anchors, verifier=lambda _p: None)


def test_verify_size_sha_file_and_collision_rejections(tmp_path):
    blob = b"synthetic-alsa-base-bytes"
    sha = hashlib.sha256(blob).hexdigest()
    rec = (
        f"Package: alsa-base\nVersion: 1.0.25+dfsg-0ubuntu7\nArchitecture: all\n"
        f"Filename: pool/main/a/alsa-driver/alsa-base_1.0.25+dfsg-0ubuntu7_all.deb\n"
        f"Size: {len(blob)}\nSHA256: {sha}\n\n"
    ).encode("utf-8")
    raw_url = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/alsa-driver/alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"
    enc_url = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/alsa-driver/alsa-base_1.0.25%2bdfsg-0ubuntu7_all.deb"
    alias_raw = "alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"
    alias_enc = "alsa-base_1.0.25%2bdfsg-0ubuntu7_all.deb"

    # 1. Wrong size even when canonical path matches
    r1, a1 = _build_verify_bundle_dir(tmp_path / "c1", {("noble", "main"): rec}, {alias_raw: [enc_url, len(blob) + 1, sha]}, {alias_raw: blob})
    with pytest.raises(b.BundleError, match="Package index identity mismatch"):
        b.verify(r1, anchors=a1, verifier=lambda _p: None)

    # 2. Wrong SHA256 even when canonical path matches
    r2, a2 = _build_verify_bundle_dir(tmp_path / "c2", {("noble", "main"): rec}, {alias_raw: [enc_url, len(blob), "0" * 64]}, {alias_raw: blob})
    with pytest.raises(b.BundleError, match="Package index identity mismatch"):
        b.verify(r2, anchors=a2, verifier=lambda _p: None)

    # 3. Corrupted physical archive file rejected even after metadata match
    r3, a3 = _build_verify_bundle_dir(tmp_path / "c3", {("noble", "main"): rec}, {alias_raw: [enc_url, len(blob), sha]}, {alias_raw: b"X" * len(blob)})
    with pytest.raises(b.BundleError, match="Archive integrity rejected"):
        b.verify(r3, anchors=a3, verifier=lambda _p: None)

    # 4. Normalized plan-path collision (raw '+' URL and '%2b' URL both present) rejected
    r4, a4 = _build_verify_bundle_dir(
        tmp_path / "c4",
        {("noble", "main"): rec},
        {alias_raw: [raw_url, len(blob), sha], alias_enc: [enc_url, len(blob), sha]},
        {alias_raw: blob, alias_enc: blob},
    )
    with pytest.raises(b.BundleError, match="Conflicting archive path identity"):
        b.verify(r4, anchors=a4, verifier=lambda _p: None)

    # 5. Normalized alias collision (distinct URLs but colliding decoded alias) rejected
    url2 = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/alsa-driver/alsa-base_1.0.25_all.deb"
    r5, a5 = _build_verify_bundle_dir(
        tmp_path / "c5",
        {("noble", "main"): rec},
        {alias_raw: [raw_url, len(blob), sha], alias_enc: [url2, len(blob), sha]},
        {alias_raw: blob, alias_enc: blob},
    )
    with pytest.raises(b.BundleError, match="Conflicting archive alias identity"):
        b.verify(r5, anchors=a5, verifier=lambda _p: None)

    # 6. Wrong component in signed Filename (pool/main/... inside universe index) rejected
    r6, a6 = _build_verify_bundle_dir(
        tmp_path / "c6",
        {("noble", "universe"): rec},
        {alias_raw: [enc_url, len(blob), sha]},
        {alias_raw: blob},
    )
    with pytest.raises(b.BundleError, match="Invalid archive pool path"):
        b.verify(r6, anchors=a6, verifier=lambda _p: None)


@pytest.mark.parametrize("bad_url", [
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%2f2_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%2F2_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%5c2_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%2e2_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%002_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/../pkg/pkg_1_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/./pkg/pkg_1_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%252b2_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%2_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_%61_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1_amd64.deb?x=1",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1_amd64.deb#frag",
    f"https://evil.example/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1_amd64.deb",
    f"https://user@snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1_amd64.deb",
    f"https://snapshot.ubuntu.com:443/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1_amd64.deb",
    "https://snapshot.ubuntu.com/ubuntu/20261010T000000Z/pool/main/a/pkg/pkg_1_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/restricted/a/pkg/pkg_1_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main//a/pkg/pkg_1_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1_amd64.txt",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/other/main/a/pkg/pkg_1_amd64.deb",
])
def test_archive_url_path_key_rejects_unsafe_encodings_and_origins(bad_url):
    with pytest.raises(b.BundleError):
        b._archive_url_path_key(bad_url)


@pytest.mark.parametrize("bad_alias", [
    "pkg_1%252b2_amd64.deb",
    "pkg_1%253a2_amd64.deb",
    "pkg_1%2f2_amd64.deb",
    "pkg_1%5c2_amd64.deb",
    "pkg_1%002_amd64.deb",
    "pkg_1%61_amd64.deb",
    "pkg_1%_amd64.deb",
    "pkg_onlytwo.deb",
])
def test_decode_archive_alias_rejects_unsafe_escapes_and_malformed_names(bad_alias):
    with pytest.raises(b.BundleError):
        b._decode_archive_alias(bad_alias)


_F01_ALSA_PATH = "pool/main/a/alsa-driver/alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"


@pytest.mark.parametrize("malformed_url", [
    f" https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/{_F01_ALSA_PATH}",
    f"\x00https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/{_F01_ALSA_PATH}",
    f"https://snap\tshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/{_F01_ALSA_PATH}",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/po\tol/main/a/alsa-driver/alsa-base_1.0.25+dfsg-0ubuntu7_all.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/alsa-driver/alsa-\tbase_1.0.25+dfsg-0ubuntu7_all.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/{_F01_ALSA_PATH} ",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/{_F01_ALSA_PATH}\r",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/{_F01_ALSA_PATH}\n",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/alsa-driver/alsa-\x7fbase_1.0.25+dfsg-0ubuntu7_all.deb",
])
def test_f01_malformed_raw_uri_controls_and_whitespace_rejected_helper_and_verify(tmp_path, malformed_url):
    # Helper-level rejection before urlsplit normalization
    with pytest.raises(b.BundleError, match="Invalid archive URL"):
        b._archive_url_path_key(malformed_url)

    # Full public verify() rejection on complete synthetic bundle fixture
    blob = b"synthetic-alsa-base-deb-bytes"
    sha = hashlib.sha256(blob).hexdigest()
    rec = (
        f"Package: alsa-base\nVersion: 1.0.25+dfsg-0ubuntu7\nArchitecture: all\n"
        f"Filename: {_F01_ALSA_PATH}\nSize: {len(blob)}\nSHA256: {sha}\n\n"
    ).encode("utf-8")
    alias = "alsa-base_1.0.25+dfsg-0ubuntu7_all.deb"
    root, anchors = _build_verify_bundle_dir(
        tmp_path,
        {("noble", "main"): rec},
        {alias: [malformed_url, len(blob), sha]},
        {alias: blob},
    )
    with pytest.raises((b.BundleError, b.normal.AcquisitionError, ValueError)):
        b.verify(root, anchors=anchors, verifier=lambda _p: None)


@pytest.mark.parametrize("url_tilde,url_plus,alias_name", [
    ("~", "+", "accountsservice_1%3a23.13.9~rc1+git-2ubuntu6.1_amd64.deb"),
    ("%7e", "+", "accountsservice_1%3a23.13.9%7erc1+git-2ubuntu6.1_amd64.deb"),
    ("%7E", "%2b", "accountsservice_1%3A23.13.9%7Erc1%2bgit-2ubuntu6.1_amd64.deb"),
    ("%7e", "%2B", "accountsservice_1%3a23.13.9~rc1%2Bgit-2ubuntu6.1_amd64.deb"),
])
def test_contract_encoded_tilde_plus_and_epoch_alias_public_verify(tmp_path, url_tilde, url_plus, alias_name):
    blob = b"synthetic-tilde-plus-epoch-deb"
    sha = hashlib.sha256(blob).hexdigest()
    rec = (
        f"Package: accountsservice\nVersion: 1:23.13.9~rc1+git-2ubuntu6.1\nArchitecture: amd64\n"
        f"Filename: pool/main/a/accountsservice/accountsservice_23.13.9~rc1+git-2ubuntu6.1_amd64.deb\n"
        f"Size: {len(blob)}\nSHA256: {sha}\n\n"
    ).encode("utf-8")
    orig_url = (
        f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/"
        f"pool/main/a/accountsservice/accountsservice_23.13.9{url_tilde}rc1{url_plus}git-2ubuntu6.1_amd64.deb"
    )
    root, anchors = _build_verify_bundle_dir(
        tmp_path,
        {("noble", "main"): rec},
        {alias_name: [orig_url, len(blob), sha]},
        {alias_name: blob},
    )
    m = b.verify(root, anchors=anchors, verifier=lambda _p: None, lists=tmp_path / "consumer_lists")
    assert m["archives"][alias_name][0] == orig_url
    assert (tmp_path / "consumer_lists").is_dir()


@pytest.mark.parametrize("colon_url", [
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/acpid/acpid_1:2.0.34_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/acpid/acpid_1%3a2.0.34_amd64.deb",
    f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/acpid/acpid_1%3A2.0.34_amd64.deb",
])
def test_contract_context_specific_colon_rejected_in_pool_url_but_allowed_in_alias(colon_url):
    # Colon / %3a is valid in archive alias (Version epoch), NOT in signed Filename / pool URL path.
    assert b._decode_archive_alias("acpid_1%3a2.0.34~rc1%2b1_amd64.deb") == ("acpid", "1:2.0.34~rc1+1", "amd64")
    with pytest.raises(b.BundleError, match="Invalid archive pool path"):
        b._archive_url_path_key(colon_url)


def test_contract_early_plan_rejection_before_archive_download_in_produce(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(b, "context", lambda: (b.REPOSITORY, 1, 1, "a" * 40))
    class _FakeJob:
        def remaining(self): return 2600.0
    monkeypatch.setattr(b.normal, "_ci_job_budget", lambda **kw: _FakeJob())
    monkeypatch.setattr(b, "sources", lambda qa: (qa / "sources.list").write_text("deb ..."))
    monkeypatch.setattr(b, "command", lambda args, limit, **kw: subprocess.CompletedProcess(args, 0, "", ""))

    def fake_materialize(_stage, root, lists):
        # Populate empty signed metadata in root/meta so _authenticate_plan_metadata runs against real meta layout
        (root / "meta").mkdir(parents=True, exist_ok=True)
        (root / "archives").mkdir(parents=True, exist_ok=True)
        lists.mkdir(parents=True, exist_ok=True)
        for s in b.SUITES:
            sha_lines = []
            for c in b.COMPONENTS:
                gz = gzip.compress(b"", mtime=0)
                (root / "meta" / f"{s}-{c}.Packages.gz").write_bytes(gz)
                sha_lines.append(f" {hashlib.sha256(b'').hexdigest()} 0 {c}/binary-amd64/Packages")
                sha_lines.append(f" {hashlib.sha256(gz).hexdigest()} {len(gz)} {c}/binary-amd64/Packages.gz")
            inrel = (f"Origin: Ubuntu\nSuite: {s}\nCodename: noble\nSHA256:\n" + "\n".join(sha_lines) + "\n").encode("utf-8")
            (root / "meta" / f"{s}.InRelease").write_bytes(inrel)
        return lists

    monkeypatch.setattr(b, "materialize_authenticated_lists", fake_materialize)
    bad_url = f"https://snapshot.ubuntu.com/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/pkg/pkg_1%402_amd64.deb"
    monkeypatch.setattr(b, "resolve", lambda *a, **kw: {"pkg_1_amd64.deb": (bad_url, 100, "a" * 64)})
    monkeypatch.setattr(b, "seed_download_loop", lambda *a, **kw: pytest.fail("must fail closed before downloading archives"))
    monkeypatch.setattr(b, "install", lambda *a, **kw: pytest.fail("must not install on early plan rejection"))

    out = tmp_path / "out"
    with pytest.raises(b.BundleError, match="Disallowed percent-encoding in archive URL"):
        b.produce(out)
    assert not (out / "bundle.tar.gz").exists()
    events, raw_out = _bundle_events(capsys)
    rej = [e for e in events if e.get("stage") == "archive_identity_rejected"]
    assert len(rej) == 1
    assert rej[0]["classification"] == "DISALLOWED_URL_PERCENT_ENCODING"
    assert rej[0]["rejected_percent_octets"] == ["%40"]
    assert rej[0]["rejected_entry_count"] == 1
    assert len(rej[0]["archive_identity_sha256"]) == 64
    assert bad_url not in raw_out and "snapshot.ubuntu.com" not in raw_out


def test_contract_diagnostics_are_sanitized_and_bounded(capsys):
    # Construct URL with secret query string and >16 distinct percent tokens
    many_octets = "".join(f"%{i:02x}" for i in range(0x41, 0x5B))
    secret_url = f"https://user:supersecret@evil.example/ubuntu/{b.normal.SNAPSHOT}/pool/main/a/p/{many_octets}.deb?token=SECRET_TOKEN_123"
    with pytest.raises(b.BundleError, match="Invalid archive URL"):
        b._archive_url_path_key(secret_url, alias="pkg_1_amd64.deb")
    events, raw_out = _bundle_events(capsys)
    rej = [e for e in events if e.get("stage") == "archive_identity_rejected"]
    assert len(rej) == 1
    assert rej[0]["classification"] == "MALFORMED_RAW_URI"
    assert len(rej[0]["rejected_percent_octets"]) == 16
    assert "supersecret" not in raw_out and "SECRET_TOKEN_123" not in raw_out and "evil.example" not in raw_out
