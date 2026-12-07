"""P0-WEB-PRECOMMIT-001: integrated backend precommit gate, bindings, TTL and security tests.

Covers canonical A01–A11, A14, A15 offline backend/host acceptance criteria.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend.app.local_product_web import PREFIX, Sessions, create_local_app
from backend.app.services.product_web_host_control import PairingControl, SecurityError, create_private_dir, restrict_owned
from backend.app.services.product_web_precommit import (
    INCOMPLETE_WARNING_CODE,
    RAW_TTL_SECONDS,
    UNVERIFIED_WARNING_CODE,
)
from backend.app.services.product_web_synthetic_runtime import ROOT
from backend.app.services.uspto_offline_renderer import FILES
from tests.e2e.provider_tripwire import ProviderTripwire

BASE = PREFIX + "/documents"
ENTRIES = json.loads((ROOT / "tests/fixtures/api-ready/v1.0.0/manifest.json").read_bytes())["fixtures"]


@pytest.fixture
def host(tmp_path):
    restrict_owned(tmp_path)
    root = create_private_dir(tmp_path / "host")
    clock = [1000.0]
    utc = [datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)]
    sessions = Sessions(clock=lambda: clock[0])
    control = PairingControl(root, sessions.approve, sessions.revoke_all).start()
    wire = ProviderTripwire().install()
    app = create_local_app(
        enabled=True, sessions=sessions, control=control,
        proxy_secret="a" * 64, backend_port=8765,
        synthetic_enabled=True, precommit_enabled=True,
        state_root=root, utc_clock=lambda: utc[0],
    )
    def client():
        return TestClient(app, base_url="https://127.0.0.1:8765", client=("127.0.0.1", 1234))
    headers = {"Origin": "https://localhost:3443", "Sec-Fetch-Site": "same-origin",
               "X-AIIP-Proxy": "a" * 64, "Content-Type": "application/json"}
    def login(http):
        pending = http.post(PREFIX + "/session/bootstrap", content="{}",
                            headers={**headers, "X-AIIP-Bootstrap": "1"}).json()
        assert sessions.approve(pending["selector"])
        response = http.post(PREFIX + "/session", content="{}",
                             headers={**headers, "X-AIIP-CSRF": pending["csrf"]})
        assert response.status_code == 200
        return {**headers, "X-AIIP-CSRF": response.json()["csrf"]}
    with client() as http:
        h = login(http)
        value = SimpleNamespace(
            http=http, headers=h, client=client, login=login, app=app,
            sessions=sessions, clock=clock, utc=utc,
            bridge=app.state.synthetic_bridge, wire=wire, root=root,
        )
        try:
            yield value
        finally:
            sessions.close()
            app.state.synthetic_bridge.close()
            control.stop()
            wire.assert_no_unexpected_activity()
            assert wire.snapshot() == {
                "provider_api_requests": 0, "unexpected_provider_client_attempts": 0,
                "unexpected_egress_attempts": 0, "negative_tripwire_blocked_attempts": 0,
            }
            wire.close()


def _upload_precommit(host, index=0, *, client=None, headers=None, content=None, filename=None, mime=None):
    entry = ENTRIES[index]
    return (client or host.http).post(
        BASE + "/precommit",
        content=(ROOT / entry["path"]).read_bytes() if content is None else content,
        headers={**(headers or host.headers),
                 "Content-Type": mime or entry["media_type"],
                 "X-AIIP-Filename": filename or entry["filename"]},
    )


def _classify(host, view, classification="CONFIDENTIAL"):
    return host.http.post(
        f'{BASE}/{view["document"]}/classification',
        headers=host.headers,
        json={
            "expected_view_selector": view["view_selector"],
            "expected_presentation_revision": view["presentation_revision"],
            "classification": classification,
        },
    )


def _save_prior(host, view, *, status="INCOMPLETE", references=None, reason="Initial manual search"):
    return host.http.post(
        f'{BASE}/{view["document"]}/prior',
        headers=host.headers,
        json={
            "expected_view_selector": view["view_selector"],
            "expected_presentation_revision": view["presentation_revision"],
            "expected_dossier_revision": view["dossier"]["revision"],
            "search_scope": "Manual USPTO keyword review",
            "limitations": "Offline synthetic check; non-exhaustive",
            "search_terms": "optical calibration OR vibrating membrane",
            "status": status,
            "references": [] if references is None else references,
            "reason": reason,
        },
    )


def _decide(host, view, choice, acks=None, reason="Explicit Human precommit decision"):
    return host.http.post(
        f'{BASE}/{view["document"]}/decision',
        headers=host.headers,
        json={
            "expected_view_selector": view["view_selector"],
            "expected_presentation_revision": view["presentation_revision"],
            "expected_binding_digest": view["binding_digest"],
            "choice": choice,
            "acknowledged_warnings": [] if acks is None else acks,
            "reason": reason,
        },
    )


def _commit(host, view, decision_selector, request_id="req-precommit-0001"):
    return host.http.post(
        f'{BASE}/{view["document"]}/commit',
        headers=host.headers,
        json={
            "decision_selector": decision_selector,
            "expected_view_selector": view["view_selector"],
            "expected_presentation_revision": view["presentation_revision"],
            "expected_binding_digest": view["binding_digest"],
            "request_id": request_id,
        },
    )


def test_default_off_profile_rejects_precommit_without_synthetic(tmp_path):
    with pytest.raises(SecurityError):
        create_local_app(enabled=False, precommit_enabled=True)
    restrict_owned(tmp_path)
    root = create_private_dir(tmp_path / "h")
    sessions = Sessions()
    control = PairingControl(root, sessions.approve, sessions.revoke_all).start()
    try:
        with pytest.raises(SecurityError):
            create_local_app(enabled=True, sessions=sessions, control=control,
                             proxy_secret="a" * 64, backend_port=8765,
                             synthetic_enabled=False, precommit_enabled=True, state_root=root)
    finally:
        sessions.close()
        control.stop()


@pytest.mark.parametrize("index", [0, 1])
def test_a01_prepare_pinned_sources_zero_c1_calls_and_end_to_end_commit(host, index):
    entry = ENTRIES[index]
    # Legacy eager POST /documents is denied in precommit profile (no bypass).
    eager = host.http.post(
        BASE, content=(ROOT / entry["path"]).read_bytes(),
        headers={**host.headers, "Content-Type": entry["media_type"], "X-AIIP-Filename": entry["filename"]},
    )
    assert eager.status_code == 409 and eager.json()["error"]["code"] == "precommit_required"

    # A01: Prepare registers source & asset metadata with ZERO C1 calls.
    res = _upload_precommit(host, index)
    assert res.status_code == 201, res.text
    view = res.json()
    assert view["source"]["sha256"] == entry["sha256"]
    assert view["source"]["size_bytes"] == entry["size_bytes"]
    assert view["source"]["media_type"] == entry["media_type"]
    assert view["commit_state"] == "PREPARED"
    assert "custody_revision" not in view
    assert view["egress_enabled"] is False
    assert view["claims_runtime_enabled"] is False
    assert view["assets"]["redraw_implemented"] is False
    assert "data" not in json.dumps(view["assets"])

    item = next(iter(host.bridge.documents.values()))
    assert item.ref is None and item.workflow is None
    # Preparation leases released; raw source still exists before commit.
    assert item.storage.path_for(item.upload_id).is_file()
    assert item.registry.get(item.upload_id) is not None
    # Pre-C1 custody routes deny.
    assert host.http.get(f'{BASE}/{view["document"]}/review', headers=host.headers).status_code == 409

    # Classify -> Save Prior -> CONTINUE with required warning acknowledgments -> Commit.
    r_cls = _classify(host, view, "CONFIDENTIAL")
    assert r_cls.status_code == 200
    view = r_cls.json()
    assert view["classification"] == "CONFIDENTIAL"

    r_prior = _save_prior(host, view)
    assert r_prior.status_code == 200
    view = r_prior.json()
    assert view["dossier"]["revision"] == 1
    assert set(view["dossier"]["required_warning_codes"]) == {UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE}

    r_dec = _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE])
    assert r_dec.status_code == 200
    view = r_dec.json()
    dec_sel = view["decision_selector"]
    assert dec_sel and view["decision"]["choice"] == "CONTINUE"

    r_commit = _commit(host, view, dec_sel, request_id="req-e2e-0001")
    assert r_commit.status_code == 200, r_commit.text
    committed = r_commit.json()
    assert committed["revision"] == 1 and committed["commit_state"] == "COMMITTED"

    # A13: Raw file and registry are absent after C1 commit.
    assert not item.storage.path_for(item.upload_id).exists()
    assert item.registry.get(item.upload_id) is None

    # Seven-original review -> ack-content -> ack-claims -> render -> 4 canonical artifacts.
    rev = host.http.get(f'{BASE}/{view["document"]}/review', headers=host.headers)
    assert rev.status_code == 200
    rev_json = rev.json()
    assert len(rev_json["originals"]) == 7
    for act in ("ack-content", "ack-claims"):
        ack = host.http.post(f'{BASE}/{view["document"]}/{act}', headers=host.headers,
                             json={"revision": rev_json["revision"], "view_id": rev_json["view_id"], "acknowledge": True})
        assert ack.status_code == 200
    rend = host.http.post(f'{BASE}/{view["document"]}/render', headers=host.headers,
                          json={"revision": rev_json["revision"], "view_id": rev_json["view_id"]})
    assert rend.status_code == 200
    artifacts = rend.json()["artifacts"]
    assert [a["filename"] for a in artifacts] == list(FILES)
    for art in artifacts:
        dl = host.http.get(f'{BASE}/{view["document"]}/revisions/1/artifacts/{art["filename"]}', headers=host.headers)
        assert dl.status_code == 200 and hashlib.sha256(dl.content).hexdigest() == art["sha256"]


def test_a02_a03_stop_missing_classification_warnings_and_mutation_invalidation(host):
    view = _upload_precommit(host, 0).json()
    # Missing classification denies decision.
    assert _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).status_code == 409

    view = _classify(host, view, "UNPUBLISHED").json()
    # Missing prior art denies decision.
    assert _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).status_code == 409

    view = _save_prior(host, view).json()
    # Missing incomplete-search warning acknowledgment denies CONTINUE.
    assert _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE]).status_code == 409

    # Valid CONTINUE issued.
    cont_view = _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).json()
    old_sel = cont_view["decision_selector"]

    # A03: STOP at the SAME dossier revision invalidates old CONTINUE approval.
    stop_view = _decide(host, cont_view, "STOP", acks=[]).json()
    assert stop_view["dossier"]["revision"] == cont_view["dossier"]["revision"]
    assert stop_view["dossier"]["latest_decision"] == "STOP"
    assert stop_view["decision"] is None
    # Attempting commit with old CONTINUE selector fails closed.
    assert _commit(host, cont_view, old_sel, request_id="req-stale-0001").status_code == 409
    assert _commit(host, stop_view, old_sel, request_id="req-stale-0002").status_code == 409

    # Re-issuing CONTINUE, then reclassifying invalidates the approval.
    cont2 = _decide(host, stop_view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).json()
    recls = _classify(host, cont2, "CONFIDENTIAL").json()
    assert recls["decision"] is None
    assert _commit(host, cont2, cont2["decision_selector"], request_id="req-stale-0003").status_code == 409
    assert _commit(host, recls, cont2["decision_selector"], request_id="req-stale-0004").status_code == 409


def test_a04_idempotent_same_request_id_and_conflict_on_different_id(host):
    view = _upload_precommit(host, 0).json()
    view = _classify(host, view, "CONFIDENTIAL").json()
    view = _save_prior(host, view).json()
    view = _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).json()
    r1 = _commit(host, view, view["decision_selector"], request_id="req-idem-0001")
    assert r1.status_code == 200
    # Same request_id returns committed status without rerunning C1.
    r2 = _commit(host, view, view["decision_selector"], request_id="req-idem-0001")
    assert r2.status_code == 200 and r2.json()["revision"] == 1
    # Different request_id conflicts.
    r3 = _commit(host, view, view["decision_selector"], request_id="req-idem-0002")
    assert r3.status_code == 409 and r3.json()["error"]["code"] == "commit_conflict"
    # Status endpoint reports COMMITTED and custody_revision=1.
    st = host.http.get(f'{BASE}/{view["document"]}/precommit-status', headers=host.headers)
    assert st.status_code == 200 and st.json()["commit_state"] == "COMMITTED" and st.json()["custody_revision"] == 1


def test_a05_a06_ttl_boundary_and_active_lease_completion(host):
    view = _upload_precommit(host, 0).json()
    view = _classify(host, view, "CONFIDENTIAL").json()
    view = _save_prior(host, view).json()
    view = _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).json()

    # Exact equality (now == ingress + 1800) must DENY new admission (TTL Option A).
    # Keep session alive by setting session deadline further out for this TTL test.
    for rec in host.sessions.authenticated.values():
        rec["deadline"] = 5000.0
    host.clock[0] = 1000.0 + RAW_TTL_SECONDS
    denied = _commit(host, view, view["decision_selector"], request_id="req-ttl-eq-0001")
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "source_unavailable"

    # A06: Admitted before expiry, clock advances past TTL DURING runtime while C1 holds lease -> completes!
    assert host.http.request("DELETE", f'{BASE}/{view["document"]}', headers=host.headers, content="{}").status_code == 200
    for rec in host.sessions.authenticated.values():
        rec["deadline"] = 6000.0
    host.clock[0] = 2900.0
    host.utc[0] = host.utc[0] + timedelta(seconds=10)
    view2 = _upload_precommit(host, 1).json()
    view2 = _classify(host, view2, "CONFIDENTIAL").json()
    view2 = _save_prior(host, view2).json()
    view2 = _decide(host, view2, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).json()

    orig_run = host.bridge.runtime.run_extraction
    def slow_run(envelope, *, correlation_id=None):
        host.clock[0] = 2900.0 + RAW_TTL_SECONDS + 50.0  # Past raw TTL while C1 lease is active
        return orig_run(envelope, correlation_id=correlation_id)
    host.bridge.runtime.run_extraction = slow_run
    try:
        host.clock[0] = 2900.0 + RAW_TTL_SECONDS - 1.0  # Strictly before expiry at entry
        ok = _commit(host, view2, view2["decision_selector"], request_id="req-ttl-lease-0001")
        assert ok.status_code == 200 and ok.json()["commit_state"] == "COMMITTED"
    finally:
        host.bridge.runtime.run_extraction = orig_run


def test_a07_source_tamper_between_prepare_and_commit_denies(host):
    view = _upload_precommit(host, 0).json()
    view = _classify(host, view, "CONFIDENTIAL").json()
    view = _save_prior(host, view).json()
    view = _decide(host, view, "CONTINUE", acks=[UNVERIFIED_WARNING_CODE, INCOMPLETE_WARNING_CODE]).json()
    item = next(iter(host.bridge.documents.values()))
    # Rewrite raw source bytes on disk -> hash mismatch denies commit.
    p = item.storage.path_for(item.upload_id)
    p.write_bytes(b"X" * len(p.read_bytes()))
    res = _commit(host, view, view["decision_selector"], request_id="req-tamper-0001")
    assert res.status_code == 409 and res.json()["error"]["code"] == "source_unavailable"


def test_a08_forbidden_client_authority_duplicate_json_and_cross_owner_denial(host):
    view = _upload_precommit(host, 0).json()
    # Forbidden authority fields rejected with 400 before state mutation.
    bad_auth = host.http.post(
        f'{BASE}/{view["document"]}/classification', headers=host.headers,
        json={"expected_view_selector": view["view_selector"],
              "expected_presentation_revision": view["presentation_revision"],
              "classification": "CONFIDENTIAL", "owner": "forged-owner"},
    )
    assert bad_auth.status_code == 400 and bad_auth.json()["error"]["code"] == "forbidden_authority_field"

    # Duplicate JSON key rejected with 400.
    dup = host.http.post(
        f'{BASE}/{view["document"]}/classification', headers=host.headers,
        content='{"classification":"PUBLIC","classification":"CONFIDENTIAL"}',
    )
    assert dup.status_code == 400

    # Cross-owner selector returns 404 without disclosure.
    with host.client() as other:
        other_headers = host.login(other)
        assert other.get(f'{BASE}/{view["document"]}/precommit', headers=other_headers).status_code == 404
        assert other.post(f'{BASE}/{view["document"]}/classification', headers=other_headers,
                          json={"expected_view_selector": view["view_selector"],
                                "expected_presentation_revision": view["presentation_revision"],
                                "classification": "PUBLIC"}).status_code == 404

    # Unsupported arbitrary upload denied with 415.
    bad_upload = _upload_precommit(host, 0, content=b"%PDF-1.4 arbitrary", filename="arbitrary.pdf")
    assert bad_upload.status_code == 415
