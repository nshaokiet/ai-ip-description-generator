"""Authenticated APT bootstrap v1: bounded seed and offline same-run restore."""
from __future__ import annotations
from contextlib import contextmanager
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
import p2_006_package_acquisition as normal

SCHEMA = 1
SEED_JOB_SECONDS = 2700
SEED_SECONDS = 2100
SEED_MAX_PASSES = 8
SEED_HTTP_BACKOFF = (30, 60, 120)
SEED_MAX_CONSECUTIVE_HTTP_FAILURES = 4
SEED_NON_HTTP_BACKOFF = 10
SEED_MAX_NON_HTTP_STALLS = 2
METADATA_STAGE_SECONDS = 300
METADATA_MAX_INRELEASE_BYTES = 2 * 1024 * 1024
METADATA_MAX_PASSES = 6
METADATA_HTTP_BACKOFF = (5, 10, 20)
METADATA_MAX_CONSECUTIVE_HTTP_FAILURES = 4
MAX_ARCHIVE = 256 * 1024**2
MAX_EXPANDED = 1024 * 1024**2
REPOSITORY = "nshaokiet/ai-ip-description-generator"
SUITES = ("noble", "noble-updates", "noble-security")
COMPONENTS = ("main", "universe")
ANCHORS = {
 "noble": "cdb2f31d809f589719a53c6ad15f255b27569c4059542ada282aaa21b8e164b0",
 "noble-updates": "20c19c7b4265ac3fd6cfa3ef5b9a5bda93d0309655c87a42b23daa0c756bb570",
 "noble-security": "802ae17a727fdaf3e561fe0d7620dd62ee6bd560299872a1a4b9a35199423294",
}
KEYRING = "/usr/share/keyrings/ubuntu-archive-keyring.gpg"
DEFINITION = Path(__file__).with_name("p2_006_qa_environment.json")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+.:~%\-]*\.deb\Z")
POOL_SEG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+.~-]*\Z")
_SAFE_PERCENT_MAP = {"2b": "+", "3a": ":", "7e": "~"}
_PERCENT_TOKEN_RE = re.compile(r"%[0-9a-fA-F]{2}|%")
HEX = re.compile(r"[a-f0-9]{64}\Z")
FIELD_NAME = re.compile(r"(?![#-])[!-9;-~][!-9;-~]*\Z")
AUTH_FIELDS = frozenset({"package", "version", "architecture", "filename", "size", "sha256"})

class BundleError(RuntimeError): pass

_ACTIVE_STAGE = "init"

def _stage(name):
    global _ACTIVE_STAGE
    _ACTIVE_STAGE = name

@contextmanager
def _isolated_tempdir(prefix, *, dir="/tmp", best_effort_cleanup=True):
    path = Path(tempfile.mkdtemp(prefix=prefix, dir=dir))
    try:
        yield path
    finally:
        primary_active = sys.exc_info()[0] is not None
        if best_effort_cleanup or primary_active:
            cleanup_errors = 0
            first_errno = None
            def _ignore_cleanup(_func, _target, exc):
                nonlocal cleanup_errors, first_errno
                cleanup_errors += 1
                if first_errno is None and isinstance(exc, OSError):
                    first_errno = exc.errno
            shutil.rmtree(path, onexc=_ignore_cleanup)
            if cleanup_errors:
                emit("cleanup_deferred", skipped_entries=cleanup_errors, errno=first_errno)
        else:
            shutil.rmtree(path)

def require(ok, message):
    if not ok: raise BundleError(message)

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""): h.update(block)
    return h.hexdigest()

def emit(stage, **fields):
    print("P2-006_BUNDLE " + json.dumps({"schema": SCHEMA, "stage": stage, **fields}, sort_keys=True), flush=True)

def unique(pairs):
    d = {}
    for k, v in pairs:
        require(k not in d, "Duplicate JSON key")
        d[k] = v
    return d

def read_json(path):
    require(Path(path).stat().st_size <= 1024*1024, "Oversized JSON")
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(BundleError("Nonfinite JSON")))

def tree(root):
    root = Path(root)
    require(not root.is_symlink() and root.is_dir(), "Unsafe root")
    result = set()
    total = 0
    for p in root.rglob("*"):
        s = p.lstat()
        require(not stat.S_ISLNK(s.st_mode), "Symlink rejected")
        if stat.S_ISDIR(s.st_mode):
            require(p.relative_to(root).as_posix() in ("meta", "archives"), "Unexpected directory")
        else:
            require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "Unsafe filesystem object")
            total += s.st_size
            require(total <= MAX_EXPANDED, "Expanded bundle too large")
            result.add(p.relative_to(root).as_posix())
    return result

def signature(path):
    r = subprocess.run(["gpgv", "--keyring", KEYRING, str(path)], capture_output=True, timeout=30)
    require(r.returncode == 0, "Ubuntu signature rejected")

def release(path, suite, *, anchors=ANCHORS, verifier=signature):
    require(not Path(path).is_symlink() and Path(path).is_file() and Path(path).stat().st_nlink==1,"Unsafe signed metadata")
    require(digest(path) == anchors[suite], "Wrong snapshot metadata")
    verifier(path)
    text = Path(path).read_text(encoding="utf-8")
    require(re.search(r"^Suite: " + re.escape(suite) + r"$", text, re.M), "Wrong suite")
    require(re.search(r"^Codename: noble$", text, re.M), "Wrong codename")
    section = re.search(r"^SHA256:\n((?: [0-9a-f]{64}\s+\d+\s+[^\n]+\n)+)", text, re.M)
    require(section is not None, "Missing authenticated SHA256 section")
    entries = {}
    for line in section[1].splitlines():
        h, size, name = line.split()
        require(name not in entries, "Duplicate signed index")
        entries[name] = (int(size), h)
    return entries

def records(stream, expected, *, suite=None, component=None):
    h = hashlib.sha256(); count = 0; fields = {}; last_key = None; line_no = 0; record_no = 1
    def _reject(category):
        emit("parser_rejection", suite=suite, component=component, record_ordinal=record_no, line_ordinal=line_no, category=category)
        raise BundleError("Malformed package record")
    while True:
        line = stream.readline(128*1024+1)
        if not line: break
        line_no += 1
        count += len(line); h.update(line)
        require(len(line) <= 128*1024 and count <= expected[0] <= MAX_EXPANDED, "Index bounds exceeded")
        if line == b"\n":
            if fields:
                yield fields
                record_no += 1
            fields = {}; last_key = None
        elif line.startswith((b" ", b"\t")):
            try:
                line.decode("utf-8")
            except UnicodeDecodeError:
                _reject("INVALID_UTF8")
            if last_key is None:
                _reject("ORPHAN_CONTINUATION")
            if last_key in AUTH_FIELDS:
                _reject("MULTILINE_AUTH_FIELD")
        else:
            try:
                decoded = line.decode("utf-8")
            except UnicodeDecodeError:
                _reject("INVALID_UTF8")
            if decoded.endswith("\n"):
                decoded = decoded[:-1]
            key, sep, rest = decoded.partition(":")
            if not sep:
                _reject("MISSING_COLON")
            if not FIELD_NAME.fullmatch(key):
                _reject("INVALID_FIELD_NAME")
            canon = key.lower()
            if canon in fields:
                _reject("DUPLICATE_FIELD_NAME")
            value = rest.lstrip(" \t").rstrip(" \t")
            if canon in AUTH_FIELDS and not value:
                _reject("EMPTY_AUTH_FIELD")
            fields[canon] = value
            last_key = canon
    if fields: yield fields
    require((count, h.hexdigest()) == expected, "Authenticated index hash/size mismatch")

def manifest(root):
    m = read_json(Path(root)/"manifest.json")
    require(type(m.get("schema")) is int,"Invalid schema type")
    require(set(m) == {"schema", "snapshot", "ubuntu", "architecture", "definition_sha256", "archives"}, "Unexpected manifest")
    require((m["schema"],m["snapshot"],m["ubuntu"],m["architecture"],m["definition_sha256"]) ==
            (SCHEMA,normal.SNAPSHOT,"24.04","amd64",digest(DEFINITION)), "Stale manifest/pins/platform")
    require(isinstance(m["archives"],dict) and 0 < len(m["archives"]) <= 1024, "Invalid closure")
    lines = []
    for name, item in m["archives"].items():
        require(isinstance(name,str) and NAME.fullmatch(name) and isinstance(item,list) and len(item)==3, "Invalid archive record")
        url,size,h = item
        require(type(size) is int and 0 < size <= MAX_ARCHIVE and isinstance(h,str) and HEX.fullmatch(h), "Invalid archive identity")
        lines.append(f"'{url}' {name} {size} SHA256:{h}")
    normal.package_plan("\n".join(lines)) # Preserve existing exact-origin validation.
    return m

def _emit_identity_rejection(classification, *, alias="", url="", rejected_entry_count=1):
    """Emit bounded, sanitized archive identity rejection telemetry; never logs raw URLs."""
    octets = sorted({m.group(0).lower() for m in _PERCENT_TOKEN_RE.finditer(f"{alias}\n{url}")})[:16]
    identity_hash = hashlib.sha256(f"{alias}\n{url}".encode("utf-8", errors="replace")).hexdigest()
    emit(
        "archive_identity_rejected",
        classification=classification,
        rejected_percent_octets=octets,
        archive_identity_sha256=identity_hash,
        rejected_entry_count=rejected_entry_count,
    )


def _decode_safe_percent(text, *, classification, message, alias="", url=""):
    """Single-pass decode of explicitly supported punctuation (%2b, %3a, %7e); reject any residual '%'."""
    def _sub(match):
        token = match.group(0)
        if len(token) == 3:
            mapped = _SAFE_PERCENT_MAP.get(token[1:].lower())
            if mapped is not None:
                return mapped
        return token
    decoded = _PERCENT_TOKEN_RE.sub(_sub, text)
    if "%" in decoded:
        _emit_identity_rejection(classification, alias=alias, url=url)
        raise BundleError(message)
    return decoded


def _validate_pool_path(rel_path, *, component=None, alias="", url=""):
    """Validate raw ASCII pool/<component>/.../*.deb path without decoding or normalizing."""
    ok = (
        isinstance(rel_path, str)
        and rel_path.isascii()
        and "%" not in rel_path
        and "\\" not in rel_path
        and rel_path.endswith(".deb")
    )
    if ok:
        parts = rel_path.split("/")
        allowed_components = (component,) if component is not None else COMPONENTS
        ok = (
            len(parts) >= 4
            and parts[0] == "pool"
            and parts[1] in allowed_components
            and all(p not in ("", ".", "..") and POOL_SEG.fullmatch(p) for p in parts)
        )
    if not ok:
        _emit_identity_rejection("INVALID_POOL_PATH", alias=alias, url=url)
        raise BundleError("Invalid archive pool path")
    return rel_path


def _archive_url_path_key(url, *, alias=""):
    """Derive strict comparison pool path via single-pass segment-level safe decoding."""
    if not (
        isinstance(url, str)
        and len(url) > 0
        and all(0x21 <= ord(c) <= 0x7E for c in url)
        and "?" not in url
        and "#" not in url
    ):
        _emit_identity_rejection("MALFORMED_RAW_URI", alias=alias, url=str(url))
        raise BundleError("Invalid archive URL")
    exact_prefix = f"https://snapshot.ubuntu.com/ubuntu/{normal.SNAPSHOT}/"
    if not url.startswith(exact_prefix):
        _emit_identity_rejection("UNTRUSTED_ORIGIN_OR_SNAPSHOT", alias=alias, url=url)
        raise BundleError("Untrusted archive URL origin or snapshot")
    parsed = urllib.parse.urlsplit(url)
    prefix = f"/ubuntu/{normal.SNAPSHOT}/"
    if not (
        parsed.scheme == "https"
        and parsed.netloc == "snapshot.ubuntu.com"
        and parsed.query == ""
        and parsed.fragment == ""
        and parsed.path.startswith(prefix)
        and parsed.path == url[len("https://snapshot.ubuntu.com"):]
    ):
        _emit_identity_rejection("UNTRUSTED_ORIGIN_OR_SNAPSHOT", alias=alias, url=url)
        raise BundleError("Untrusted archive URL origin or snapshot")
    rel = url[len(exact_prefix):]
    raw_segments = rel.split("/")
    if not (
        len(raw_segments) >= 4
        and raw_segments[0] == "pool"
        and raw_segments[1] in COMPONENTS
        and raw_segments[-1].endswith(".deb")
    ):
        _emit_identity_rejection("INVALID_POOL_PATH", alias=alias, url=url)
        raise BundleError("Invalid archive pool path")
    decoded_segments = [
        _decode_safe_percent(
            seg,
            classification="DISALLOWED_URL_PERCENT_ENCODING",
            message="Disallowed percent-encoding in archive URL",
            alias=alias,
            url=url,
        )
        for seg in raw_segments
    ]
    return _validate_pool_path("/".join(decoded_segments), alias=alias, url=url)


def _decode_archive_alias(name, *, url=""):
    """Single-pass decode of explicitly supported alias escapes (%2b, %3a, %7e); reject all others."""
    if not (isinstance(name, str) and name.isascii() and NAME.fullmatch(name)):
        _emit_identity_rejection("INVALID_ARCHIVE_ALIAS", alias=str(name), url=url)
        raise BundleError("Invalid archive alias")
    decoded = _decode_safe_percent(
        name,
        classification="DISALLOWED_ALIAS_PERCENT_ENCODING",
        message="Disallowed percent-encoding in archive alias",
        alias=name,
        url=url,
    )
    parts = decoded.removesuffix(".deb").split("_")
    if not (len(parts) == 3 and all(parts)):
        _emit_identity_rejection("INVALID_ARCHIVE_ALIAS", alias=name, url=url)
        raise BundleError("Wrong package version/architecture alias")
    return tuple(parts)


def _authenticate_plan_metadata(root, archives, *, anchors=ANCHORS, verifier=signature, lists=None):
    """Shared metadata-only authentication binding plan entries to signed InRelease/Packages."""
    root = Path(root)
    targets = {}
    seen_aliases = set()
    for name, (url, size, h) in archives.items():
        path_key = _archive_url_path_key(url, alias=name)
        alias_id = _decode_archive_alias(name, url=url)
        if path_key in targets:
            _emit_identity_rejection("CANONICAL_PATH_COLLISION", alias=name, url=url)
            raise BundleError("Conflicting archive path identity")
        if alias_id in seen_aliases:
            _emit_identity_rejection("CANONICAL_ALIAS_COLLISION", alias=name, url=url)
            raise BundleError("Conflicting archive alias identity")
        seen_aliases.add(alias_id)
        targets[path_key] = (name, size, h, alias_id)
    authenticated = {}
    expected_meta = set()
    if lists is not None:
        require(not Path(lists).exists(), "Require fresh lists")
        Path(lists).mkdir(mode=0o755)
    for suite in SUITES:
        rel = f"meta/{suite}.InRelease"; expected_meta.add(rel)
        signed = release(root/rel, suite, anchors=anchors, verifier=verifier)
        if lists is not None:
            shutil.copyfile(root/rel, Path(lists)/f"snapshot.ubuntu.com_ubuntu_{normal.SNAPSHOT}_dists_{suite}_InRelease")
        for component in COMPONENTS:
            rel = f"meta/{suite}-{component}.Packages.gz"; expected_meta.add(rel)
            require(f"{component}/binary-amd64/Packages" in signed, "Missing component")
            dest = None
            if lists is not None:
                dest = (Path(lists)/f"snapshot.ubuntu.com_ubuntu_{normal.SNAPSHOT}_dists_{suite}_{component}_binary-amd64_Packages").open("wb")
            try:
                with gzip.open(root/rel, "rb") as stream:
                    class Tee:
                        def readline(self, n):
                            b = stream.readline(n)
                            if dest is not None: dest.write(b)
                            return b
                    for rec in records(Tee(), signed[f"{component}/binary-amd64/Packages"], suite=suite, component=component):
                        filename = rec.get("filename", "")
                        if not filename or filename not in targets:
                            continue
                        name, size, h, alias_id = targets[filename]
                        _validate_pool_path(filename, component=component, alias=name)
                        require(filename.startswith("pool/" + component + "/") and rec.get("architecture") in ("amd64", "all"), "Wrong package architecture/source")
                        require(re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", rec.get("package", "")) and rec.get("version"), "Missing package identity")
                        require(rec.get("size") == str(size) and rec.get("sha256") == h, "Package index identity mismatch")
                        identity = (rec["package"], rec["version"], rec["architecture"])
                        require(alias_id == identity, "Wrong package version/architecture alias")
                        pins = read_json(DEFINITION)["packages"]
                        require(rec["package"] not in pins or rec["version"] == pins[rec["package"]], "Wrong pinned package version")
                        require(name not in authenticated or authenticated[name] == identity, "Ambiguous package metadata")
                        authenticated[name] = identity
            finally:
                if dest is not None: dest.close()
    missing = sorted(set(archives) - set(authenticated))
    if missing:
        first_name = missing[0]
        first_url = archives[first_name][0]
        _emit_identity_rejection(
            "MISSING_AUTHENTICATED_METADATA",
            alias=first_name,
            url=first_url,
            rejected_entry_count=len(missing),
        )
        raise BundleError("Missing authenticated archive metadata")
    return authenticated, expected_meta


def verify(root, *, anchors=ANCHORS, verifier=signature, lists=None):
    root = Path(root); actual = tree(root); m = manifest(root)
    authenticated, expected_meta = _authenticate_plan_metadata(
        root, m["archives"], anchors=anchors, verifier=verifier, lists=lists
    )
    expected = {"manifest.json"} | expected_meta | {"archives/" + n for n in m["archives"]}
    require(actual == expected, "Unauthorized or missing bundle files")
    for name, (_, size, h) in m["archives"].items():
        f = root / "archives" / name
        require(f.stat().st_size == size and digest(f) == h, "Archive integrity rejected")
    emit("verified", archives=len(authenticated), bytes=sum(v[1] for v in m["archives"].values()))
    return m

def unpack(bundle, target):
    bundle=Path(bundle);target=Path(target)
    require(bundle.is_file() and not bundle.is_symlink() and bundle.stat().st_nlink==1 and bundle.stat().st_size<=MAX_ARCHIVE,"Unsafe bundle")
    require(not target.exists(),"Fresh extraction directory required")
    target.mkdir(mode=0o700);seen=set();total=0
    with tarfile.open(bundle,"r:gz") as tar:
        for member in tar:
            name=member.name
            require(member.isfile() and name not in seen and (name=="manifest.json" or re.fullmatch(r"meta/(?:noble(?:-updates|-security)?)(?:\.InRelease|-(?:main|universe)\.Packages\.gz)",name) or (name.startswith("archives/") and NAME.fullmatch(name[9:]))),"Unsafe tar member")
            total+=member.size;require(0<=member.size<=MAX_EXPANDED and total<=MAX_EXPANDED,"Tar expansion exceeded")
            seen.add(name);dest=target/name;dest.parent.mkdir(exist_ok=True)
            src=tar.extractfile(member);require(src is not None,"Missing tar stream")
            with dest.open("xb") as out:shutil.copyfileobj(src,out)
    return target

def definition_packages():
    d=read_json(DEFINITION)
    require((d["snapshot"],d["ubuntu"],d["architecture"])==(normal.SNAPSHOT,"24.04","amd64"),"Changed definition")
    return [f"{k}={v}" for k,v in d["packages"].items()]

def sources(qa):
    qa=Path(qa);qa.chmod(0o755)
    (qa/"sources.list").write_text("".join(f"deb [signed-by={KEYRING}] https://snapshot.ubuntu.com/ubuntu/{normal.SNAPSHOT} {s} main universe\n" for s in SUITES))

def apt_args(qa,lists,cache,extra,*,empty=False):
    base=["apt-get","-o",f"Dir::Etc::sourcelist={qa/'sources.list'}","-o","Dir::Etc::sourceparts=-","-o",f"Dir::State::lists={lists}","-o",f"Dir::Cache::archives={cache}","-o","Acquire::Check-Valid-Until=false","-o","Acquire::ForceHash=sha256","-o","Acquire::Retries=0","-o","Acquire::http::Timeout=30","-o","Acquire::https::Timeout=30"]
    if empty:base += ["-o","Dir::State::status=/dev/null"]
    return base+extra+["install","-y","--no-install-recommends","--allow-downgrades",*definition_packages()]

def command(args,limit,*,root=False,stage="command",stdout=None):
    require(limit>5,"Insufficient command budget")
    start=time.monotonic()
    r=subprocess.run((["sudo"] if root else [])+["timeout","--signal=TERM","--kill-after=5s",f"{limit-5}s",*args],text=True,stdout=stdout or subprocess.PIPE,stderr=subprocess.PIPE,timeout=limit,env={**os.environ,"LC_ALL":"C"})
    emit(stage,wrapper_returncode=r.returncode,native_apt_exit_code="NOT_OBSERVED",elapsed_seconds=round(time.monotonic()-start,6),effective_limit=limit)
    if stage=="seed_download" and r.stdout:print(r.stdout)
    if r.stderr:print(r.stderr,file=sys.stderr)
    return r

def resolve(qa,lists,cache,*,empty=False,limit=30):
    r=command(apt_args(qa,lists,cache,["--print-uris","--download-only"],empty=empty),limit,root=True,stage="plan")
    require(r.returncode==0 and not any(x.startswith(("E:","W:")) for x in (r.stdout+r.stderr).splitlines()),"Native plan rejected")
    return normal.package_plan(r.stdout)


def progress(root,plan):
    root=Path(root);total=0;complete=0;partial=0
    for name,(_,size,h) in plan.items():
        for suffix in ("", ".part"):
            path=root/(name+suffix)
            if not path.exists() and not path.is_symlink():continue
            st=path.lstat();require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size<=size,"Unsafe seed staging file")
            if not suffix:
                require(st.st_size==size and digest(path)==h,"Seed archive integrity failed")
                total+=size;complete+=1
            else:partial+=st.st_size
    require({x.name for x in root.iterdir()} <= set(plan)|{n+".part" for n in plan},"Unexpected seed staging object")
    return complete,total,partial

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def _inrelease_url(suite):
    return f"https://snapshot.ubuntu.com/ubuntu/{normal.SNAPSHOT}/dists/{suite}/InRelease"


def _packages_gz_url(suite, comp):
    return f"https://snapshot.ubuntu.com/ubuntu/{normal.SNAPSHOT}/dists/{suite}/{comp}/binary-amd64/Packages.gz"


def _expected_meta_names():
    return frozenset({f"{s}.InRelease" for s in SUITES} | {f"{s}-{c}.Packages.gz" for s in SUITES for c in COMPONENTS})


def _download_meta_object(url, part, *, max_bytes, deadline, clock, opener, target_name, expected_size=None, expected_sha256=None):
    remaining = deadline - clock()
    require(remaining > 0, "Metadata acquisition deadline exceeded")
    client = opener or urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"Accept-Encoding": "identity"})
    try:
        response = client.open(req, timeout=min(30, remaining))
    except urllib.error.HTTPError as exc:
        emit("seed_meta_http", target=target_name, status=exc.code)
        if exc.code in (500, 502, 503, 504):
            return "TRANSIENT_HTTP_5XX"
        raise BundleError(f"Metadata HTTP rejected ({exc.code})") from exc
    except ssl.SSLError as exc:
        raise BundleError("Metadata TLS verification failed") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ssl.SSLError):
            raise BundleError("Metadata TLS verification failed") from exc
        if isinstance(exc.reason, TimeoutError):
            return "TRANSIENT_TIMEOUT"
        raise BundleError("Metadata transport rejected") from exc
    except TimeoutError:
        return "TRANSIENT_TIMEOUT"
    try:
        with response:
            require(response.status == 200, "Unexpected metadata HTTP status")
            require(response.geturl() == url, "Unexpected metadata origin or redirect")
            require(response.headers.get("Content-Encoding", "identity") == "identity", "Unexpected metadata content encoding")
            cl_hdr = response.headers.get("Content-Length")
            cl = None
            if cl_hdr is not None:
                require(isinstance(cl_hdr, str) and cl_hdr.isdecimal(), "Invalid metadata Content-Length")
                cl = int(cl_hdr)
                if expected_size is not None:
                    require(cl == expected_size, "Metadata Content-Length mismatch")
                else:
                    require(0 < cl <= max_bytes, "Metadata Content-Length out of bounds")
            h = hashlib.sha256()
            count = 0
            with part.open("wb") as out:
                while True:
                    require(clock() < deadline, "Metadata acquisition deadline exceeded")
                    block = response.read(64 * 1024)
                    if not block:
                        break
                    count += len(block)
                    require(count <= max_bytes, "Metadata response size limit exceeded")
                    h.update(block)
                    out.write(block)
            require(count > 0, "Empty metadata response")
            if cl is not None:
                require(count == cl, "Metadata truncated relative to Content-Length")
            if expected_size is not None:
                require(count == expected_size, "Metadata byte count mismatch")
            if expected_sha256 is not None:
                require(h.hexdigest() == expected_sha256, "Metadata digest mismatch")
        return "OK"
    except TimeoutError:
        part.unlink(missing_ok=True)
        return "TRANSIENT_TIMEOUT"
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def fetch_metadata(
    stage_dir,
    *,
    anchors=ANCHORS,
    verifier=signature,
    opener=None,
    clock=time.monotonic,
    sleeper=time.sleep,
    deadline_seconds=METADATA_STAGE_SECONDS,
):
    """Acquire and authenticate exactly 3 InRelease + 6 binary-amd64/Packages.gz in-run."""
    stage_dir = Path(stage_dir)
    require(not stage_dir.is_symlink() and stage_dir.is_dir(), "Unsafe metadata staging directory")
    require(not any(stage_dir.iterdir()), "Fresh metadata staging directory required")
    require(0 < deadline_seconds <= METADATA_STAGE_SECONDS, "Invalid metadata stage deadline")
    deadline = clock() + deadline_seconds
    signed_tables = {}
    verified_packages = set()
    consecutive_stalls = 0
    for iteration in range(METADATA_MAX_PASSES):
        pass_transient = False
        made_progress = False
        for suite in SUITES:
            if suite in signed_tables:
                continue
            part = stage_dir / f"{suite}.InRelease.part"
            final = stage_dir / f"{suite}.InRelease"
            status = _download_meta_object(
                _inrelease_url(suite),
                part,
                max_bytes=METADATA_MAX_INRELEASE_BYTES,
                deadline=deadline,
                clock=clock,
                opener=opener,
                target_name=f"{suite}.InRelease",
            )
            if status != "OK":
                pass_transient = True
                continue
            try:
                require(clock() < deadline, "Metadata acquisition deadline exceeded")
                signed = release(part, suite, anchors=anchors, verifier=verifier)
                for comp in COMPONENTS:
                    gz_key = f"{comp}/binary-amd64/Packages.gz"
                    raw_key = f"{comp}/binary-amd64/Packages"
                    require(gz_key in signed and raw_key in signed, "Missing required signed component index")
                    require(0 < signed[gz_key][0] <= MAX_ARCHIVE and 0 < signed[raw_key][0] <= MAX_EXPANDED, "Signed metadata bounds exceeded")
                part.replace(final)
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            signed_tables[suite] = signed
            made_progress = True
        for suite in SUITES:
            if suite not in signed_tables:
                continue
            signed = signed_tables[suite]
            for comp in COMPONENTS:
                key = (suite, comp)
                if key in verified_packages:
                    continue
                comp_size, comp_sha = signed[f"{comp}/binary-amd64/Packages.gz"]
                raw_expected = signed[f"{comp}/binary-amd64/Packages"]
                part = stage_dir / f"{suite}-{comp}.Packages.gz.part"
                final = stage_dir / f"{suite}-{comp}.Packages.gz"
                status = _download_meta_object(
                    _packages_gz_url(suite, comp),
                    part,
                    max_bytes=comp_size,
                    expected_size=comp_size,
                    expected_sha256=comp_sha,
                    deadline=deadline,
                    clock=clock,
                    opener=opener,
                    target_name=f"{suite}-{comp}.Packages.gz",
                )
                if status != "OK":
                    pass_transient = True
                    continue
                try:
                    with gzip.open(part, "rb") as gz:
                        for _ in records(gz, raw_expected, suite=suite, component=comp):
                            require(clock() < deadline, "Metadata acquisition deadline exceeded")
                    part.replace(final)
                except (gzip.BadGzipFile, zlib.error, EOFError, OSError) as exc:
                    part.unlink(missing_ok=True)
                    raise BundleError("Malformed gzip package index") from exc
                except BaseException:
                    part.unlink(missing_ok=True)
                    raise
                verified_packages.add(key)
                made_progress = True
        if len(signed_tables) == len(SUITES) and len(verified_packages) == len(SUITES) * len(COMPONENTS):
            require({p.name for p in stage_dir.iterdir()} == _expected_meta_names(), "Unexpected metadata staging object")
            emit("seed_meta_complete", inrelease_count=len(signed_tables), packages_count=len(verified_packages), passes=iteration + 1)
            return signed_tables
        require(pass_transient, "Seed metadata incomplete")
        consecutive_stalls = 0 if made_progress else consecutive_stalls + 1
        if consecutive_stalls >= METADATA_MAX_CONSECUTIVE_HTTP_FAILURES:
            raise BundleError("Seed metadata transient failure limit reached")
        if iteration == METADATA_MAX_PASSES - 1:
            raise BundleError("Seed metadata pass budget exhausted")
        delay = METADATA_HTTP_BACKOFF[min(max(consecutive_stalls - 1, 0), len(METADATA_HTTP_BACKOFF) - 1)]
        remaining = deadline - clock()
        require(remaining > delay + 5, "Insufficient metadata backoff budget")
        emit("seed_meta_retry", pass_number=iteration + 1, verified_inrelease=len(signed_tables), verified_packages=len(verified_packages), backoff_seconds=delay, remaining_seconds=round(remaining, 6))
        sleeper(delay)
    raise BundleError("Seed metadata pass budget exhausted")


def materialize_authenticated_lists(stage_dir, root, lists, *, anchors=ANCHORS, verifier=signature):
    """Promote completely authenticated 9-object metadata into root/meta and fresh APT lists."""
    stage_dir = Path(stage_dir); root = Path(root); lists = Path(lists)
    require(not stage_dir.is_symlink() and stage_dir.is_dir(), "Unsafe metadata staging directory")
    actual_names = set()
    for p in stage_dir.iterdir():
        st = p.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "Unsafe staged metadata object")
        actual_names.add(p.name)
    require(actual_names == _expected_meta_names(), "Incomplete or unexpected authenticated metadata")
    require(not lists.exists(), "Require fresh lists")
    (root / "meta").mkdir(exist_ok=True); (root / "archives").mkdir(exist_ok=True)
    lists.mkdir(mode=0o755)
    try:
        for suite in SUITES:
            src_in = stage_dir / f"{suite}.InRelease"
            signed = release(src_in, suite, anchors=anchors, verifier=verifier)
            shutil.copyfile(src_in, root / "meta" / f"{suite}.InRelease")
            shutil.copyfile(src_in, lists / f"snapshot.ubuntu.com_ubuntu_{normal.SNAPSHOT}_dists_{suite}_InRelease")
            for comp in COMPONENTS:
                src_gz = stage_dir / f"{suite}-{comp}.Packages.gz"
                gz_key = f"{comp}/binary-amd64/Packages.gz"
                raw_key = f"{comp}/binary-amd64/Packages"
                require(gz_key in signed and raw_key in signed, "Missing required signed component index")
                require((src_gz.stat().st_size, digest(src_gz)) == signed[gz_key], "Staged compressed index mismatch")
                shutil.copyfile(src_gz, root / "meta" / f"{suite}-{comp}.Packages.gz")
                dest_path = lists / f"snapshot.ubuntu.com_ubuntu_{normal.SNAPSHOT}_dists_{suite}_{comp}_binary-amd64_Packages"
                try:
                    with dest_path.open("wb") as dest, gzip.open(src_gz, "rb") as stream:
                        class Tee:
                            def readline(self, n):
                                b = stream.readline(n)
                                dest.write(b)
                                return b
                        for _ in records(Tee(), signed[raw_key], suite=suite, component=comp):
                            pass
                except (gzip.BadGzipFile, zlib.error, EOFError, OSError) as exc:
                    raise BundleError("Malformed gzip package index") from exc
    except BaseException:
        shutil.rmtree(lists, ignore_errors=True)
        raise
    return lists

def fetch(plan,root):
    """Child process: finite outer timeout; unverified partials never published."""
    plan=normal.package_plan("\n".join(f"'{u}' {n} {z} SHA256:{h}" for n,(u,z,h) in plan.items()))
    root=Path(root);progress(root,plan)
    for name,(url,size,h) in plan.items():
        final=root/name;part=root/(name+".part")
        if final.exists():continue
        offset=part.stat().st_size if part.exists() else 0
        if offset==size:
            require(digest(part)==h,"Full staged archive hash mismatch");part.rename(final);continue
        headers={"Accept-Encoding":"identity"}
        if offset:headers["Range"]=f"bytes={offset}-"
        try:
            response=urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url,headers=headers),timeout=30)
        except urllib.error.HTTPError as exc:
            emit("seed_http",status=exc.code)
            return 75 if exc.code in (500,502,503,504) else 65
        except (urllib.error.URLError,TimeoutError,OSError):return 65
        with response:
            require(response.geturl()==url and response.headers.get("Content-Encoding","identity")=="identity","Unexpected transport identity")
            if response.status==206:
                match=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",response.headers.get("Content-Range",""))
                require(match and tuple(map(int,match.groups()))==(offset,size-1,size),"Invalid resume range")
                mode="ab" if offset else "wb"
            elif response.status==200:
                require(not response.headers.get("Content-Range"),"Unexpected range header")
                offset=0;mode="wb" # Restart only unverified partial if origin ignores Range.
            else:raise BundleError("Unexpected HTTP status")
            require(response.headers.get("Content-Length")==str(size-offset),"Transport size identity rejected")
            with part.open(mode) as out:
                count=offset
                while True:
                    block=response.read1(64*1024)
                    if not block:break
                    count+=len(block);require(count<=size,"Oversized archive response");out.write(block);out.flush()
            require(count==size and digest(part)==h,"Complete archive hash/size mismatch")
            part.rename(final)
    return 0

class SeedBudget:
    def __init__(self,clock=time.monotonic,job=None):
        self.clock=clock;self.deadline=clock()+SEED_SECONDS
        self.job=job if job is not None else normal._ci_job_budget(expected_job="apt-bootstrap",job_seconds=SEED_JOB_SECONDS)
        require(self.job is not None,"Seed requires verified CI job timing")
    def limit(self,maximum=300):
        value=min(maximum,self.deadline-self.clock(),self.job.remaining()-600)
        require(value>5,"Seed acquisition budget exhausted")
        return value

def populate_metadata(qa,lists,root):
    (root/"meta").mkdir();(root/"archives").mkdir()
    for suite in SUITES:
        src=lists/f"snapshot.ubuntu.com_ubuntu_{normal.SNAPSHOT}_dists_{suite}_InRelease"
        signed=release(src,suite);shutil.copyfile(src,root/"meta"/f"{suite}.InRelease")
        for comp in COMPONENTS:
            base=lists/f"snapshot.ubuntu.com_ubuntu_{normal.SNAPSHOT}_dists_{suite}_{comp}_binary-amd64_Packages"
            candidates=[Path(str(base)+x) for x in ("",".lz4",".xz",".gz",".bz2") if Path(str(base)+x).is_file()]
            require(len(candidates)==1 and not candidates[0].is_symlink(),"Missing or ambiguous native index")
            raw=qa/f"{suite}-{comp}.plain"
            with raw.open("w") as out:
                r=subprocess.run(["/usr/lib/apt/apt-helper","cat-file",str(candidates[0])],stdout=out,stderr=subprocess.PIPE,timeout=60)
            require(r.returncode==0 and (raw.stat().st_size,digest(raw))==signed[f"{comp}/binary-amd64/Packages"],"Transformed index mismatch")
            with raw.open("rb") as src,gzip.open(root/"meta"/f"{suite}-{comp}.Packages.gz","wb",compresslevel=1) as dst:shutil.copyfileobj(src,dst)
            raw.unlink()

def install(bundle,*,seed=False):
    # APT owns 0700 partial directories; cleanup defers unremovable entries without masking errors.
    with _isolated_tempdir("p2-006-restore.",dir="/tmp",best_effort_cleanup=True) as qa:
        _stage("restore_unpack");sources(qa);root=unpack(bundle,qa/"bundle");lists=qa/"lists"
        _stage("restore_verify");m=verify(root,lists=lists)
        _stage("restore_apt_dirs");cache=qa/"archives";cache.mkdir(mode=0o755)
        subprocess.run(["sudo","install","-d","-o","_apt","-g","root","-m","700",str(cache/"partial")],check=True,timeout=10)
        _stage("restore_plan");plan=resolve(qa,lists,cache)
        _stage("restore_copy")
        for name,identity in plan.items():
            require(name in m["archives"] and tuple(m["archives"][name])==identity,"Missing required consumer archive;no delta allowed")
            shutil.copyfile(root/"archives"/name,cache/name)
        _stage("restore_check_cache");normal.check_cache(cache,plan,complete=True)
        _stage("restore_install")
        if seed:
            result=command(apt_args(qa,lists,cache,["--no-download"]),120,root=True,stage="seed_offline_install")
            require(result.returncode==0,"Seed offline installation failed")
            subprocess.run([sys.executable,str(Path(__file__).with_name("verify_p2_006_qa_environment.py"))],check=True,timeout=30)
        else:
            normal.acquire_and_install(qa,lists,cache,definition_packages(),verified_plan=plan)
        emit("offline_install_verified",required_archives=len(plan),seed=seed)

def context():
    repo=os.environ.get("GITHUB_REPOSITORY");run=os.environ.get("GITHUB_RUN_ID","");attempt=os.environ.get("GITHUB_RUN_ATTEMPT","")
    head=os.environ.get("P2_BUNDLE_HEAD","")
    require(repo==REPOSITORY and run.isdecimal() and int(run)>0 and attempt.isdecimal() and int(attempt)>0 and re.fullmatch(r"[0-9a-f]{40}",head),"Invalid producer context")
    actual=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(actual==head,"Candidate checkout mismatch")
    return repo,int(run),int(attempt),head

def seed_download_loop(plan, planfile, staging, budget, *, run_command=command, sleeper=time.sleep):
    last = (0, 0, 0)
    non_http_stalls = 0
    http_failures = 0
    for iteration in range(SEED_MAX_PASSES):
        pass_number = iteration + 1
        r = run_command([sys.executable, __file__, "fetch", str(planfile), str(staging)], budget.limit(), stage="seed_download")
        current = progress(staging, plan)
        rem_acq = round(budget.deadline - budget.clock(), 6)
        rem_job = round(budget.job.remaining(), 6)
        if r.returncode == 0:
            classification = "COMPLETE_OR_CLEAN_RETURN"
        elif r.returncode == 75:
            classification = "TRANSIENT_HTTP_5XX"
        elif r.returncode == 124:
            classification = "WRAPPER_TIMEOUT_124"
        else:
            classification = "PERMANENT_OR_UNCLASSIFIED"
            emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=http_failures, backoff_seconds=0, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="FAIL_CLOSED_NON_RETRYABLE")
            raise BundleError("Seed permanent/integrity/transport rejection")
        if current[0] == len(plan):
            emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=0, backoff_seconds=0, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="COMPLETE")
            return
        made_progress = sum(current[1:]) > sum(last[1:])
        last = current
        if r.returncode == 75:
            http_failures += 1
            non_http_stalls = 0
            if http_failures >= SEED_MAX_CONSECUTIVE_HTTP_FAILURES:
                emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=http_failures, backoff_seconds=0, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="HTTP_5XX_LIMIT_REACHED")
                raise BundleError("Seed transient HTTP 5xx limit reached")
            if iteration == SEED_MAX_PASSES - 1:
                emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=http_failures, backoff_seconds=0, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="PASS_BUDGET_EXHAUSTED")
                raise BundleError("Seed pass budget exhausted")
            delay = SEED_HTTP_BACKOFF[http_failures - 1]
            avail = min(budget.deadline - budget.clock(), budget.job.remaining() - 600)
            if avail <= delay + 5:
                emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=http_failures, backoff_seconds=delay, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="INSUFFICIENT_BACKOFF_BUDGET")
                raise BundleError("Insufficient seed backoff budget")
            emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=http_failures, backoff_seconds=delay, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="RETRY_HTTP_5XX_BACKOFF")
            sleeper(delay)
        else:
            http_failures = 0
            non_http_stalls = non_http_stalls + 1 if not made_progress else 0
            if non_http_stalls >= SEED_MAX_NON_HTTP_STALLS:
                emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=0, backoff_seconds=0, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="NON_HTTP_STALLED_TWICE")
                raise BundleError("Seed stalled twice")
            if iteration == SEED_MAX_PASSES - 1:
                emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=0, backoff_seconds=0, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="PASS_BUDGET_EXHAUSTED")
                raise BundleError("Seed pass budget exhausted")
            delay = SEED_NON_HTTP_BACKOFF
            avail = min(budget.deadline - budget.clock(), budget.job.remaining() - 600)
            if avail <= delay + 5:
                emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=0, backoff_seconds=delay, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="INSUFFICIENT_BACKOFF_BUDGET")
                raise BundleError("Insufficient seed backoff budget")
            emit("seed_progress", pass_number=pass_number, classification=classification, consecutive_http_failures=0, backoff_seconds=delay, verified_count=current[0], verified_bytes=current[1], unverified_partial_bytes=current[2], remaining_seconds=rem_acq, remaining_job_seconds=rem_job, stall_disposition="RETRY_NON_HTTP_PROGRESS" if made_progress else "RETRY_NON_HTTP_NO_PROGRESS")
            sleeper(delay)
    raise BundleError("Seed pass budget exhausted")


def produce(out):
    _stage("produce_context");context();out=Path(out);out.mkdir(exist_ok=True);bundle=out/"bundle.tar.gz"
    require(not out.is_symlink() and {x.name for x in out.iterdir()} <= {"bundle.tar.gz"},"Unsafe cache contents")
    if bundle.exists():
        _stage("produce_cache_verify")
        with _isolated_tempdir("p2-006-cache.",dir="/tmp",best_effort_cleanup=False) as t:verify(unpack(bundle,t/"data"))
        emit("cache",disposition="HIT_VERIFIED")
    else:
        emit("cache",disposition="MISS_SEED")
        _stage("seed_budget");budget=SeedBudget()
        with _isolated_tempdir("p2-006-seed.",dir="/tmp",best_effort_cleanup=True) as qa:
            _stage("seed_indexes");sources(qa)
            meta_stage=qa/"meta-stage";meta_stage.mkdir(mode=0o700)
            meta_limit=budget.limit(METADATA_STAGE_SECONDS)
            r=command([sys.executable,__file__,"fetch_meta",str(meta_stage),str(meta_limit)],meta_limit,stage="seed_indexes")
            require(r.returncode==0,"Seed indexes incomplete")
            _stage("seed_metadata");root=qa/"data";root.mkdir()
            lists=materialize_authenticated_lists(meta_stage,root,qa/"lists")
            _stage("seed_plan");native_cache=qa/"resolver-cache";native_cache.mkdir();(native_cache/"partial").mkdir()
            plan=resolve(qa,lists,native_cache,empty=True,limit=budget.limit(30))
            _stage("seed_plan_verify");_authenticate_plan_metadata(root,plan)
            m={"schema":SCHEMA,"snapshot":normal.SNAPSHOT,"ubuntu":"24.04","architecture":"amd64","definition_sha256":digest(DEFINITION),"archives":plan}
            (root/"manifest.json").write_text(json.dumps(m,sort_keys=True));planfile=qa/"plan.json";planfile.write_text(json.dumps(plan))
            _stage("seed_download");staging=qa/"staging";staging.mkdir()
            seed_download_loop(plan,planfile,staging,budget)
            budget.limit() # Include all acquisition/control work in global accounting.
            _stage("seed_copy")
            for name in plan:shutil.copyfile(staging/name,root/"archives"/name)
            _stage("seed_verify");verify(root)
            _stage("seed_pack")
            with tarfile.open(bundle,"w:gz",compresslevel=1) as tar:
                for rel in sorted(tree(root)):tar.add(root/rel,arcname=rel,recursive=False)
            _stage("seed_size_check");require(bundle.stat().st_size<=MAX_ARCHIVE,"Bundle artifact size cap exceeded")
    _stage("seed_install");install(bundle,seed=True)
    _stage("seed_output")
    require(normal._ci_job_budget(expected_job="apt-bootstrap",job_seconds=SEED_JOB_SECONDS).remaining()>60,"Seed publication reserve exhausted")
    h=digest(bundle)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write(f"bundle_sha256={h}\n")
    emit("seed_ready",bundle_bytes=bundle.stat().st_size,bundle_sha256=h)


def download_artifact(artifact_id, expected_digest, inner_digest, out, *, opener=None):
    repo,run,attempt,head=context()
    require(str(artifact_id).isdecimal() and int(artifact_id)>0 and HEX.fullmatch(expected_digest) and HEX.fullmatch(inner_digest),"Invalid artifact binding")
    token=os.environ.get("GH_TOKEN","");require(token,"Read-only Actions token required")
    api=f"https://api.github.com/repos/{repo}/actions/artifacts/{artifact_id}"
    client=opener or urllib.request.build_opener(NoRedirect)
    headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}
    with client.open(urllib.request.Request(api,headers=headers),timeout=30) as response:
        raw=response.read(1024*1024+1);require(len(raw)<=1024*1024,"Oversized artifact metadata");meta=json.loads(raw,object_pairs_hook=unique)
    require(meta.get("id")==int(artifact_id) and not meta.get("expired") and meta.get("digest")=="sha256:"+expected_digest,"Artifact identity/digest mismatch")
    require(meta.get("workflow_run",{}).get("id")==run and meta["workflow_run"].get("head_sha")==head,"Wrong artifact producer")
    require(meta.get("name")==f"p2-006-apt-{run}-{attempt}" and 0<meta.get("size_in_bytes",0)<=MAX_ARCHIVE+1024*1024,"Wrong artifact envelope")
    try:
        client.open(urllib.request.Request(api+"/zip",headers=headers),timeout=30)
        raise BundleError("Expected signed artifact redirect")
    except urllib.error.HTTPError as redirect:
        require(redirect.code==302,"Artifact download rejected")
        url=redirect.headers.get("Location","")
    parsed=urllib.parse.urlsplit(url)
    require(parsed.scheme=="https" and not parsed.username and not parsed.password and parsed.port in (None,443) and (parsed.hostname or "").endswith((".blob.core.windows.net",".actions.githubusercontent.com")),"Untrusted artifact redirect")
    # New unauthenticated request:never forward GitHub Authorization to blob storage.
    with client.open(urllib.request.Request(url),timeout=30) as response:
        data=response.read(MAX_ARCHIVE+1024*1024+1)
    require(len(data)<=MAX_ARCHIVE+1024*1024 and hashlib.sha256(data).hexdigest()==expected_digest,"Artifact ZIP digest mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist();require(len(infos)==1 and infos[0].filename=="bundle.tar.gz" and 0<infos[0].file_size<=MAX_ARCHIVE and not stat.S_ISLNK(infos[0].external_attr>>16),"Unsafe artifact ZIP")
        require(z.testzip() is None,"Artifact CRC mismatch");content=z.read(infos[0])
    require(hashlib.sha256(content).hexdigest()==inner_digest,"Inner bundle digest mismatch")
    out=Path(out);out.mkdir(exist_ok=True);require(not out.is_symlink() and not any(out.iterdir()),"Fresh artifact output required")
    (out/"bundle.tar.gz").write_bytes(content)
    emit("artifact_verified",artifact_id=int(artifact_id),producer_run=run,producer_attempt=attempt,bytes=len(data),sha256=expected_digest)

def main():
    _stage("init")
    try:
        mode=sys.argv[1]
        if mode=="produce":produce(Path(sys.argv[2]))
        elif mode=="install":install(Path(sys.argv[2]))
        elif mode=="fetch":_stage("fetch");return fetch(read_json(Path(sys.argv[2])),Path(sys.argv[3]))
        elif mode=="fetch_meta":
            _stage("seed_indexes")
            limit=float(sys.argv[3]) if len(sys.argv)>3 else METADATA_STAGE_SECONDS
            fetch_metadata(Path(sys.argv[2]),deadline_seconds=limit)
            return 0
        elif mode=="artifact":_stage("artifact");download_artifact(*sys.argv[2:])
        else:raise BundleError("Invalid bundle operation")
        return 0
    except (BundleError,normal.AcquisitionError,OSError,ValueError,KeyError,subprocess.SubprocessError,tarfile.TarError,zipfile.BadZipFile,EOFError,TypeError) as exc:
        emit("failure",disposition="FAIL_CLOSED",failed_stage=_ACTIVE_STAGE,error_type=type(exc).__name__,errno=exc.errno if isinstance(exc,OSError) else None,reason=str(exc) if isinstance(exc,BundleError) else "DETAIL_WITHHELD")
        return 65

if __name__=="__main__":raise SystemExit(main())
