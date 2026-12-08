"""Bounded S2-local owner gateway. Revocation never takes workflow/custody locks."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import threading

from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from backend.app.core.config import Settings
from backend.app.services.business_document_outputs import BUSINESS_FILES, BUSINESS_LABELS
from backend.app.services.confidentiality import CLASSIFICATIONS, ConsentError, OfflineConfidentialityGate
from backend.app.services.custody_review import review_documents
from backend.app.services.document_assets import AssetInspectionError, DocumentAssetInspector
from backend.app.services.document_parsing import DocumentPreparationService
from backend.app.services.document_registry import DocumentRecord, DocumentRegistry
from backend.app.services.document_storage import DocumentStorage
from backend.app.services.document_validation import DocumentValidator
from backend.app.services.manual_prior_art import ManualPriorArtWorkflow, PriorArtError
from backend.app.services.product_synthetic_workflow import OfflineSyntheticWorkflow
from backend.app.services.product_web_host_control import create_private_dir, safe_path, SecurityError
from backend.app.services.product_web_precommit import (
    HEX32,
    HEX64,
    KNOWN_WARNING_CODES,
    PRECOMMIT_JSON_LIMIT,
    PRECOMMIT_VIEW_LIMIT,
    RAW_TTL_SECONDS,
    REQUEST_ID_RE,
    CommitAttempt,
    PrecommitDecision,
    PrecommitError,
    PrecommitState,
    UploadStamp,
    project_asset_metadata,
    reject_forbidden_and_unknown_keys,
    require_precommit,
    validate_safe_uint,
)
from backend.app.services.product_web_synthetic_runtime import PINS, PinnedSyntheticRuntime
from backend.app.services.product_web_publication import PublicationGate, PublicationError
from backend.app.services.supported_draft_claims_validation import sha256_canonical
from backend.app.services.uspto_offline_renderer import FILES

BODY_LIMIT = 2048
REVIEW_LIMIT = 8 * 1024 * 1024
ARTIFACT_LIMIT = 8 * 1024 * 1024
OP_SECONDS = 120


class BridgeError(Exception):
    def __init__(self, status=409, code="document_unavailable"):
        self.status, self.code = status, code


def require(value, status=409, code="document_unavailable"):
    if not value:
        raise BridgeError(status, code)


@dataclass
class Document:
    owner: str
    token: str = field(repr=False)
    selector: str = field(default_factory=lambda: secrets.token_hex(16))
    epoch: int = 0
    operation: int = 0
    retired: bool = False
    ref: object = None
    workflow: object = None
    view: str | None = None
    digest: str | None = None
    export: object = None
    business_exports: dict[str, object] = field(default_factory=dict)
    root: Path | None = None
    upload_id: str | None = None
    storage: object = None
    registry: object = None
    precommit: PrecommitState | None = None
    deadline: float = 0


class SyntheticBridge:
    def __init__(self, sessions, root, *, precommit_enabled=False, utc_clock=None):
        safe_path(root, directory=True)
        self.root = create_private_dir(root / "s2")
        self.sessions = sessions
        self.precommit_enabled = bool(precommit_enabled)
        self.utc_clock = utc_clock or (lambda: datetime.now(timezone.utc))
        self.process_generation = secrets.token_hex(16)
        self.runtime = PinnedSyntheticRuntime()
        self.lock, self.capacity = threading.RLock(), threading.Lock()
        self.documents = {}
        self.publication = PublicationGate(root)
        self.pending_revocations = set()
        self.revocation_flush = threading.Lock()
        self.closed = self.quarantined = False
        self.stopping = threading.Event()
        # Session notifications only touch our small metadata lock, never custody.
        sessions.on_invalidate = self.revoke
        sessions.after_invalidate = self.flush_revocations
        self.maintenance = threading.Thread(target=self._maintenance, daemon=True)
        self.maintenance.start()

    def revoke(self, owner):
        with self.lock:
            self.pending_revocations.add(owner)
            item = self.documents.get(owner)
            if item is not None:
                item.retired = True
                item.epoch += 1
                item.view = item.export = None
                item.business_exports.clear()

    def flush_revocations(self):
        # Called only after releasing Sessions/gateway/custody locks. The gate
        # acquisition is the cross-process acknowledgment, not an HTTP recheck.
        if not self.revocation_flush.acquire(timeout=1):
            self.quarantined = True
            raise PublicationError()
        try:
            with self.lock:
                owners = set(self.pending_revocations)
            if not owners:
                return
            try:
                self.publication.invalidate(owners)
            except PublicationError:
                self.quarantined = True
                raise
            with self.lock:
                self.pending_revocations.difference_update(owners)
        finally:
            self.revocation_flush.release()

    def _live(self, item, epoch, deadline):
        # Lock order is always Sessions -> gateway; never acquire workflow here.
        with self.sessions.lock:
            record = self.sessions.authority(item.token)
            with self.lock:
                require(not self.closed and not self.quarantined and record["owner"] == item.owner
                        and self.documents.get(item.owner) is item and not item.retired
                        and item.epoch == epoch and self.sessions.clock() < deadline, 401,
                        "authority_revoked")

    def _dispose(self, item):
        try:
            if item.workflow is not None:
                item.workflow.close()
            if item.storage is not None and item.upload_id:
                require(item.storage.delete(item.upload_id), 503, "cleanup_failed")
            if item.root is not None:
                safe_path(item.root, directory=True)
                for name in ("exports", "uploads"):
                    path = item.root / name
                    if path.exists():
                        safe_path(path, directory=True)
                        path.rmdir()  # Only known, now-empty owned directories.
                item.root.rmdir()
            with self.lock:
                if self.documents.get(item.owner) is item:
                    del self.documents[item.owner]
        except Exception:
            with self.lock:
                self.quarantined = True  # Never reuse failed-cleanup state/capacity.

    def _reap(self):
        with self.lock:
            retired = tuple(item for item in self.documents.values() if item.retired)
        for item in retired:
            self._dispose(item)

    def _maintenance(self):
        while not self.stopping.wait(0.1):
            with self.sessions.lock:
                if not self.sessions.closed:
                    self.sessions._sweep()
            try:
                self.flush_revocations()
            except PublicationError:
                continue  # Sealed, not reset; host teardown reports quarantine.
            if self.capacity.acquire(blocking=False):
                try:
                    self._reap()
                finally:
                    self.capacity.release()

    def close(self):
        with self.lock:
            self.closed = True
            for item in self.documents.values():
                item.retired = True
                item.epoch += 1
        self.stopping.set()
        self.maintenance.join(1)
        self.publication.invalidate(close=True)
        # This is a bounded wait, not forced thread termination.
        if not self.capacity.acquire(timeout=5):
            raise SecurityError()
        try:
            self._reap()
            if self.quarantined or self.maintenance.is_alive():
                raise SecurityError()
            self.root.rmdir()
            self.publication.dispose()
        finally:
            self.capacity.release()

    def cancel(self, token, selector):
        with self.sessions.lock:
            record = self.sessions.authority(token)
            with self.lock:
                item = self.documents.get(record["owner"])
                require(item is not None and item.selector == selector and not item.retired, 404)
                self.revoke(item.owner)
        self.flush_revocations()
        if self.capacity.acquire(blocking=False):
            try:
                self._reap()
            finally:
                self.capacity.release()

    async def execute(self, token, selector, action, data, *, source=None, request_path="", ingress_started_monotonic=None):
        if self.precommit_enabled and action == "intake":
            raise BridgeError(409, "precommit_required")
        if not self.precommit_enabled and action.startswith("precommit-"):
            raise BridgeError(404, "not_found")
        # Reserve before submitting to a thread pool. At most one task, no work queue.
        with self.sessions.lock:
            owner = self.sessions.authority(token)["owner"]
            with self.lock:
                existing = self.documents.get(owner)
                if action not in {"intake", "precommit-intake"}:
                    require(existing is not None and not existing.retired and existing.selector == selector, 404)
            require(self.capacity.acquire(blocking=False), 429, "capacity")
            try:
                with self.lock:
                    require(not self.closed and not self.quarantined, 503)
                    item = self.documents.get(owner)
                    if action in {"intake", "precommit-intake"}:
                        require(item is None, 409, "document_capacity")
                        require(len(self.documents) < 2, 429, "capacity")
                        item = Document(owner, token)
                        self.documents[owner] = item
                    require(item is not None and not item.retired
                            and (action in {"intake", "precommit-intake"} or item.selector == selector), 404)
                    if self.precommit_enabled and action in {
                        "review", "ack-content", "ack-claims", "render", "download",
                        "render-business", "download-business",
                    }:
                        require(item.ref is not None, 409, "precommit_required")
                    epoch = item.epoch
                    item.operation += 1
                    operation = item.operation
                    deadline = min(self.sessions.authority(token)["deadline"], self.sessions.clock() + OP_SECONDS)
                    budget_ms = (deadline - self.sessions.clock()) * 1000
                    item.deadline = deadline
            except BaseException:
                self.capacity.release()
                raise
        future = asyncio.create_task(run_in_threadpool(
            self._work, item, epoch, deadline, action, data, source, ingress_started_monotonic))
        try:
            result = await asyncio.wait_for(asyncio.shield(future), OP_SECONDS)
            if result.status_code < 400:
                if action in {"precommit-classification", "precommit-prior", "precommit-decision"}:
                    await run_in_threadpool(self.publication.invalidate, {item.owner})
                precommit_subject = action in {
                    "precommit-intake", "precommit-view", "precommit-prior",
                    "precommit-classification", "precommit-decision", "precommit-status",
                }
                session_hash = hashlib.sha256(item.token.encode()).hexdigest()
                if precommit_subject:
                    subject_kind = "PRECOMMIT"
                    subject_revision = item.precommit.presentation_revision
                    binding_digest = item.precommit.binding_digest(item.owner, session_hash)
                else:
                    subject_kind = "CUSTODY"
                    subject_revision = item.ref.revision
                    binding_digest = (
                        item.precommit.binding_digest(item.owner, session_hash)
                        if item.precommit is not None
                        else hashlib.sha256(f"{item.owner}:{item.selector}:{item.ref.revision}".encode()).hexdigest()
                    )
                await run_in_threadpool(
                    self.publication.issue, item, epoch, operation, action,
                    request_path, budget_ms, result, lambda: self._live(item, epoch, deadline),
                    subject_kind=subject_kind, subject_revision=subject_revision,
                    binding_digest=binding_digest,
                )
            else:
                await run_in_threadpool(self.flush_revocations)
                return result, None
            self._live(item, epoch, deadline)
            return result, lambda: self._live(item, epoch, deadline)
        except TimeoutError:
            self.revoke(owner)
            await run_in_threadpool(self.flush_revocations)
            future.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
            raise BridgeError(504, "operation_expired") from None
        except BaseException:
            # Thread may still compute. Fence it immediately, then its finally reaps.
            self.revoke(owner)
            await run_in_threadpool(self.flush_revocations)
            # Retrieve late exceptions without exposing content to event-loop logging.
            future.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
            raise

    def _work_precommit(self, item, epoch, deadline, action, data, source, ingress_started_monotonic):
        session_hash = hashlib.sha256(item.token.encode()).hexdigest()
        now_mono = self.sessions.clock()
        now_utc = self.utc_clock()
        if action == "precommit-intake":
            ingress_mono = now_mono if ingress_started_monotonic is None else ingress_started_monotonic
            filename, media_type, raw = source
            item.root = create_private_dir(self.root / item.selector)
            item.registry = DocumentRegistry()
            item.storage = DocumentStorage(
                create_private_dir(item.root / "uploads"),
                ttl_seconds=RAW_TTL_SECONDS, max_upload_bytes=BODY_LIMIT,
                read_chunk_bytes=BODY_LIMIT, on_removed=item.registry.remove,
            )
            item.upload_id = item.storage.allocate_id()
            path = item.storage.path_for(item.upload_id)
            with path.open("xb") as stream:
                stream.write(raw)
            validator = DocumentValidator(Settings(storage_root=item.storage.root))
            val_result = validator.validate(path, filename=filename, declared_mime=media_type)
            raw_sha256 = hashlib.sha256(raw).hexdigest()
            item.registry.register(DocumentRecord(
                item.upload_id, filename, media_type, len(raw), val_result.page_count, raw_sha256,
            ))
            def allow_assets(req):
                return (self._allowed(item, epoch, item.deadline)
                        and req.owner == item.owner and req.actor == item.owner
                        and req.document_id == item.upload_id)
            inspector = DocumentAssetInspector(
                item.storage, item.registry,
                DocumentPreparationService(item.storage, item.registry),
                validator, authorizer=allow_assets,
            )
            manifest = inspector.inspect(
                item.upload_id, owner=item.owner, actor=item.owner, context="P0_WEB_PRECOMMIT_PREPARE",
            )
            asset_metadata, asset_digest = project_asset_metadata(manifest)
            def allow_conf(req):
                return (self._allowed(item, epoch, item.deadline)
                        and req.owner == item.owner and req.actor == item.owner
                        and req.action in {"CLASSIFY", "REVOKE_EGRESS"})
            def allow_prior(req):
                return (self._allowed(item, epoch, item.deadline)
                        and req.owner == item.owner and req.actor == item.owner
                        and req.document_id == item.upload_id)
            stamp = UploadStamp(
                document_id=item.upload_id, registered_sha256=raw_sha256,
                size_bytes=len(raw), media_type=media_type, file_name=filename,
                page_count=val_result.page_count,
                ingress_started_monotonic=float(ingress_mono),
                expiry_monotonic=float(ingress_mono) + RAW_TTL_SECONDS,
                process_generation=self.process_generation,
                recorded_at_utc=now_utc.astimezone(timezone.utc).isoformat(),
            )
            st = PrecommitState(
                process_generation=self.process_generation, stamp=stamp,
                confidentiality=OfflineConfidentialityGate(authorizer=allow_conf, clock=self.utc_clock),
                prior_art=ManualPriorArtWorkflow(item.storage, item.registry, authorizer=allow_prior, clock=self.utc_clock),
                asset_metadata=asset_metadata, asset_digest=asset_digest,
                last_monotonic=float(ingress_mono), last_utc=now_utc.astimezone(timezone.utc),
            )
            st.check_clock(now_mono, now_utc)
            st.check_source_fresh(now_mono, item.storage, item.registry)
            st.append_audit("PREPARE", item.owner, session_hash, now_utc, "PREPARED")
            item.precommit = st
            body = json.dumps(st.build_view(item.selector, item.owner, session_hash),
                              ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= PRECOMMIT_VIEW_LIMIT, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=201)

        st = item.precommit
        require(st is not None, 404)
        st.check_clock(now_mono, now_utc)

        if action == "precommit-view":
            if item.ref is None:
                st.check_source_fresh(now_mono, item.storage, item.registry)
            view = st.build_view(item.selector, item.owner, session_hash,
                                 committed_revision=item.ref.revision if item.ref is not None else None)
            body = json.dumps(view, ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= PRECOMMIT_VIEW_LIMIT, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=200)

        if action == "precommit-status":
            commit_state = st.commit_attempt.state if st.commit_attempt is not None else "PREPARED"
            payload = {
                "contract_version": "1.0.0",
                "document": item.selector,
                "presentation_revision": st.presentation_revision,
                "binding_digest": st.binding_digest(item.owner, session_hash),
                "commit_state": commit_state,
                "request_id": st.commit_attempt.request_id if st.commit_attempt is not None else None,
                "error_code": st.commit_attempt.error_code if st.commit_attempt is not None else None,
                "synthetic_draft": True,
                "filing_ready": False,
                "claims_runtime_enabled": False,
            }
            if item.ref is not None:
                payload["custody_revision"] = item.ref.revision
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= PRECOMMIT_VIEW_LIMIT, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=200)

        # All mutating precommit actions require uncommitted live source.
        if action in {"precommit-classification", "precommit-prior", "precommit-decision"}:
            require_precommit(item.ref is None, 409, "already_committed")
            st.check_source_fresh(now_mono, item.storage, item.registry)

        if action == "precommit-classification":
            reject_forbidden_and_unknown_keys(
                data, {"expected_view_selector", "expected_presentation_revision", "classification"},
            )
            exp_rev = validate_safe_uint(data.get("expected_presentation_revision"), min_value=1)
            exp_view = data.get("expected_view_selector")
            require_precommit(type(exp_view) is str and HEX32.fullmatch(exp_view) is not None, 400, "invalid_input")
            classification = data.get("classification")
            require_precommit(type(classification) is str and classification in CLASSIFICATIONS, 400, "invalid_classification")
            require_precommit(exp_view == st.view_selector and exp_rev == st.presentation_revision, 409, "stale_view")
            src_rev = st.source_revision_for_confidentiality()
            receipt = st.confidentiality.classify(
                src_rev, owner=item.owner, classification=classification,
                actor=item.owner, context="P0_WEB_PRECOMMIT_CLASSIFY",
            )
            st.classification = classification
            st.classification_epoch += 1
            st.confidentiality_digest = sha256_canonical({
                "classification": classification,
                "epoch": st.classification_epoch,
                "recorded_at": receipt.recorded_at.isoformat(),
            })
            st.invalidate_decision()
            st.append_audit("CLASSIFY", item.owner, session_hash, now_utc, classification)
            body = json.dumps(st.build_view(item.selector, item.owner, session_hash),
                              ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= PRECOMMIT_VIEW_LIMIT, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=200)

        if action == "precommit-prior":
            search, reason = st.parse_manual_search(data)
            exp_view = data["expected_view_selector"]
            exp_rev = data["expected_presentation_revision"]
            exp_dossier = data["expected_dossier_revision"]
            require_precommit(HEX32.fullmatch(exp_view) is not None, 400, "invalid_input")
            require_precommit(
                exp_view == st.view_selector and exp_rev == st.presentation_revision and exp_dossier == st.dossier_revision,
                409, "stale_view",
            )
            snapshot = st.prior_art.save(
                item.upload_id, search, owner=item.owner, expected_revision=exp_dossier,
                actor=item.owner, context="P0_WEB_PRECOMMIT_PRIOR", reason=reason,
            )
            st.dossier_revision = snapshot.dossier_revision
            st.dossier_digest = snapshot.dossier_sha256
            st.dossier_content = review_documents(snapshot.content)
            st.latest_decision_choice = None
            st.invalidate_decision()
            st.append_audit("SAVE_PRIOR", item.owner, session_hash, now_utc, f"rev:{snapshot.dossier_revision}")
            body = json.dumps(st.build_view(item.selector, item.owner, session_hash),
                              ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= PRECOMMIT_VIEW_LIMIT, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=200)

        if action == "precommit-decision":
            reject_forbidden_and_unknown_keys(data, {
                "expected_view_selector", "expected_presentation_revision",
                "expected_binding_digest", "choice", "acknowledged_warnings", "reason",
            })
            exp_rev = validate_safe_uint(data.get("expected_presentation_revision"), min_value=1)
            exp_view = data.get("expected_view_selector")
            exp_binding = data.get("expected_binding_digest")
            choice = data.get("choice")
            ack_warnings = data.get("acknowledged_warnings", [])
            reason = data.get("reason", "")
            require_precommit(
                type(exp_view) is str and HEX32.fullmatch(exp_view) is not None
                and type(exp_binding) is str and HEX64.fullmatch(exp_binding) is not None
                and type(choice) is str and choice in {"STOP", "CONTINUE"}
                and type(ack_warnings) is list and all(type(w) is str and w in KNOWN_WARNING_CODES for w in ack_warnings)
                and type(reason) is str and bool(reason.strip()),
                400, "invalid_input",
            )
            require_precommit(exp_view == st.view_selector and exp_rev == st.presentation_revision, 409, "stale_view")
            require_precommit(st.binding_digest(item.owner, session_hash) == exp_binding, 409, "stale_binding")
            require_precommit(st.classification in CLASSIFICATIONS, 409, "classification_required")
            require_precommit(st.dossier_revision >= 1, 409, "prior_art_required")
            required_codes = set(st.required_warning_codes())
            ack_set = set(ack_warnings)
            if choice == "CONTINUE":
                require_precommit(required_codes.issubset(ack_set), 409, "warnings_unacknowledged")
            snapshot = st.prior_art.decide(
                item.upload_id, owner=item.owner, expected_revision=st.dossier_revision,
                choice=choice, actor=item.owner, context="P0_WEB_PRECOMMIT_DECISION", reason=reason,
            )
            latest_event = snapshot.audit[-1]
            st.latest_decision_event_seq = latest_event.sequence
            st.latest_decision_event_sha256 = latest_event.sha256
            st.latest_decision_choice = choice
            # Advance presentation/epoch and rotate nonce so any prior approval is invalid even at same dossier rev.
            st.invalidate_decision(rotate_nonce=True)
            new_binding = st.binding_digest(item.owner, session_hash)
            decision_selector = secrets.token_hex(16)
            if choice == "CONTINUE":
                st.active_decision = PrecommitDecision(
                    selector=decision_selector, choice="CONTINUE", binding_digest=new_binding,
                    warning_codes=tuple(sorted(ack_set)),
                    actor_ref=hashlib.sha256(item.owner.encode()).hexdigest()[:16],
                    recorded_at_utc=now_utc.astimezone(timezone.utc).isoformat(),
                    expiry_monotonic=st.stamp.expiry_monotonic,
                )
            else:
                st.active_decision = None
            st.append_audit("DECISION", item.owner, session_hash, now_utc, choice)
            view = st.build_view(item.selector, item.owner, session_hash)
            view["decision_selector"] = decision_selector if choice == "CONTINUE" else None
            body = json.dumps(view, ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= PRECOMMIT_VIEW_LIMIT, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=200)

        if action == "precommit-commit":
            reject_forbidden_and_unknown_keys(data, {
                "decision_selector", "expected_view_selector",
                "expected_presentation_revision", "expected_binding_digest", "request_id",
            })
            decision_selector = data.get("decision_selector")
            exp_view = data.get("expected_view_selector")
            exp_rev = validate_safe_uint(data.get("expected_presentation_revision"), min_value=1)
            exp_binding = data.get("expected_binding_digest")
            request_id = data.get("request_id")
            require_precommit(
                type(decision_selector) is str and HEX32.fullmatch(decision_selector) is not None
                and type(exp_view) is str and HEX32.fullmatch(exp_view) is not None
                and type(exp_binding) is str and HEX64.fullmatch(exp_binding) is not None
                and type(request_id) is str and REQUEST_ID_RE.fullmatch(request_id) is not None,
                400, "invalid_input",
            )
            if st.commit_attempt is not None:
                if (st.commit_attempt.request_id == request_id
                        and st.commit_attempt.state == "COMMITTED"
                        and item.ref is not None):
                    projection = item.workflow.review(item.ref)
                    value = {
                        "document": item.selector, "revision": item.ref.revision,
                        "state": projection.state, "commit_state": "COMMITTED",
                        "request_id": request_id, "synthetic_draft": True,
                        "filing_ready": False, "claims_runtime_enabled": False,
                    }
                    body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
                    self._live(item, epoch, deadline)
                    return Response(body, media_type="application/json", status_code=200)
                raise PrecommitError(409, "commit_conflict")
            st.check_source_fresh(now_mono, item.storage, item.registry)
            require_precommit(exp_view == st.view_selector and exp_rev == st.presentation_revision, 409, "stale_view")
            require_precommit(st.classification in CLASSIFICATIONS, 409, "classification_required")
            require_precommit(st.dossier_revision >= 1, 409, "prior_art_required")
            current_binding = st.binding_digest(item.owner, session_hash)
            require_precommit(current_binding == exp_binding, 409, "stale_binding")
            dec = st.active_decision
            require_precommit(
                dec is not None and not dec.consumed and dec.choice == "CONTINUE"
                and dec.selector == decision_selector and dec.binding_digest == current_binding,
                409, "decision_required",
            )
            require_precommit(set(st.required_warning_codes()).issubset(set(dec.warning_codes)), 409, "warnings_unacknowledged")
            assessment = st.prior_art.assess_drafting(
                item.upload_id, owner=item.owner, expected_revision=st.dossier_revision,
                actor=item.owner, context="P0_WEB_PRECOMMIT_COMMIT",
            )
            require_precommit(
                assessment.allowed is True and assessment.decision_sha256 == st.latest_decision_event_sha256,
                409, "decision_required",
            )
            st.commit_attempt = CommitAttempt(
                request_id=request_id, decision_selector=decision_selector,
                binding_digest=current_binding, state="RESERVED",
            )
            entry_expired = [False]
            def c1_entry_validator(doc_id, _custody_owner, sha256_val):
                self._live(item, epoch, item.deadline)
                now_m = self.sessions.clock()
                now_u = self.utc_clock()
                st.check_clock(now_m, now_u)
                if st.is_source_expired(now_m):
                    entry_expired[0] = True
                    return False
                if (doc_id != st.stamp.document_id or sha256_val != st.stamp.registered_sha256
                        or st.active_decision is None or st.active_decision.consumed
                        or st.active_decision.choice != "CONTINUE"
                        or st.active_decision.selector != decision_selector):
                    return False
                cur_hash = hashlib.sha256(item.token.encode()).hexdigest()
                if st.binding_digest(item.owner, cur_hash) != st.active_decision.binding_digest:
                    return False
                st.active_decision.consumed = True
                st.commit_attempt.state = "RUNNING"
                return True

            def authorized():
                try:
                    self._live(item, epoch, item.deadline)
                    return True
                except Exception:
                    return False

            item.workflow = OfflineSyntheticWorkflow(
                item.storage, item.registry,
                DocumentPreparationService(item.storage, item.registry),
                output_root=create_private_dir(item.root / "exports"),
                extraction_runtime=self.runtime, fixtures=self.runtime.fixtures,
                authorize_invocation=authorized,
                review_authorizer=lambda actor, context, decision: (
                    actor == item.owner and context == "S2_LOCAL_CONTENT_REVIEW"
                    and decision in {"CONTENT_REVIEW_ACKNOWLEDGED", "CLAIMS_INCOMPLETE_ACKNOWLEDGED"}),
                enabled=True, clock=self.sessions.clock,
                entry_validator=c1_entry_validator,
            )
            try:
                item.ref = item.workflow.start(item.upload_id)
            except Exception as exc:
                code = getattr(exc, "code", "")
                st.commit_attempt.state = "DENIED" if code in {"ENTRY_DENIED", "SOURCE_MISSING", "SOURCE_HASH_MISMATCH", "SOURCE_NOT_ADMITTED"} else "QUARANTINED"
                st.commit_attempt.error_code = "source_unavailable" if entry_expired[0] or code in {"SOURCE_MISSING", "SOURCE_HASH_MISMATCH", "SOURCE_NOT_ADMITTED"} else "entry_denied" if code == "ENTRY_DENIED" else "commit_failed"
                if st.commit_attempt.state == "QUARANTINED":
                    self.quarantined = True
                    raise PrecommitError(503, st.commit_attempt.error_code) from None
                raise PrecommitError(409, st.commit_attempt.error_code) from None
            st.commit_attempt.state = "COMMITTED"
            st.append_audit("COMMIT", item.owner, session_hash, self.utc_clock(), f"custody_rev:{item.ref.revision}")
            projection = item.workflow.review(item.ref)
            value = {
                "document": item.selector, "revision": item.ref.revision,
                "state": projection.state, "commit_state": "COMMITTED",
                "request_id": request_id, "synthetic_draft": True,
                "filing_ready": False, "claims_runtime_enabled": False,
            }
            body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
            require(len(body) <= 8192, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=200)

        raise BridgeError(404, "not_found")

    def _work(self, item, epoch, deadline, action, data, source, ingress_started_monotonic=None):
        try:
            self._live(item, epoch, deadline)
            if action.startswith("precommit-"):
                return self._work_precommit(item, epoch, deadline, action, data, source, ingress_started_monotonic)
            if action == "intake":
                filename, media_type, raw = source
                item.root = create_private_dir(self.root / item.selector)
                registry = DocumentRegistry()
                item.storage = DocumentStorage(create_private_dir(item.root / "uploads"),
                    ttl_seconds=1800, max_upload_bytes=BODY_LIMIT, read_chunk_bytes=BODY_LIMIT,
                    on_removed=registry.remove)
                item.upload_id = item.storage.allocate_id()
                path = item.storage.path_for(item.upload_id)
                with path.open("xb") as stream:
                    stream.write(raw)
                result = DocumentValidator(Settings(storage_root=item.storage.root)).validate(
                    path, filename=filename, declared_mime=media_type)
                registry.register(DocumentRecord(item.upload_id, filename, media_type, len(raw),
                                                  result.page_count, hashlib.sha256(raw).hexdigest()))
                def authorized():
                    try:
                        self._live(item, epoch, item.deadline)
                        return True
                    except Exception:
                        return False
                item.workflow = OfflineSyntheticWorkflow(item.storage, registry,
                    DocumentPreparationService(item.storage, registry),
                    output_root=create_private_dir(item.root / "exports"), extraction_runtime=self.runtime,
                    fixtures=self.runtime.fixtures, authorize_invocation=authorized,
                    review_authorizer=lambda actor, context, decision: (
                        actor == item.owner and context == "S2_LOCAL_CONTENT_REVIEW"
                        and decision in {"CONTENT_REVIEW_ACKNOWLEDGED", "CLAIMS_INCOMPLETE_ACKNOWLEDGED"}),
                    enabled=True, clock=self.sessions.clock)
                item.ref = item.workflow.start(item.upload_id)
            else:
                if action not in {"review", "download", "download-business"}:
                    fields = (
                        {"revision", "view_id"}
                        | ({"acknowledge"} if action in {"ack-content", "ack-claims"} else set())
                        | ({"template_language"} if action == "render-business" else set())
                    )
                    require(set(data) == fields and type(data.get("revision")) is int
                            and type(data.get("view_id")) is str, 400, "invalid_input")
                    if action in {"ack-content", "ack-claims"}:
                        require(data["acknowledge"] is True, 400, "invalid_input")
                    if action == "render-business":
                        require(type(data.get("template_language")) is str
                                and data["template_language"] in BUSINESS_LABELS, 400, "invalid_input")
                    require(type(data.get("revision")) is int and data["revision"] == item.ref.revision
                            and item.view is not None and data.get("view_id") == item.view)
                if action in {"ack-content", "ack-claims"}:
                    item.workflow.acknowledge(item.ref, review_snapshot_sha256=item.digest,
                        actor=item.owner, context="S2_LOCAL_CONTENT_REVIEW", acknowledge=True,
                        incomplete_claims=action == "ack-claims")
                elif action == "render":
                    item.export = item.workflow.render(item.ref)
                    require(len(item.export.artifacts) == 4)
                    for artifact in item.export.artifacts:
                        require(0 < artifact.size_bytes <= ARTIFACT_LIMIT, 503, "response_limit")
                        # Verify every file before exposing ANY part of the bundle.
                        item.workflow.download(item.ref, filename=artifact.filename,
                                               manifest_sha256=item.export.manifest_sha256)
                elif action == "render-business":
                    lang = data["template_language"]
                    biz_export = item.workflow.render_business(item.ref, template_language=lang)
                    require(len(biz_export.artifacts) == 6)
                    for artifact in biz_export.artifacts:
                        require(0 < artifact.size_bytes <= ARTIFACT_LIMIT, 503, "response_limit")
                        item.workflow.download_business(
                            item.ref, template_language=lang, filename=artifact.filename,
                            manifest_sha256=biz_export.manifest_sha256,
                        )
                    item.business_exports[lang] = biz_export
                elif action == "download":
                    require(item.export is not None and data["revision"] == item.ref.revision, 409)
                    require(data["filename"] in FILES, 404)
                    payload = item.workflow.download(item.ref, filename=data["filename"],
                                                    manifest_sha256=item.export.manifest_sha256)
                    require(0 < len(payload) <= ARTIFACT_LIMIT, 503, "response_limit")
                    artifact = next(a for a in item.export.artifacts if a.filename == data["filename"])
                    self._live(item, epoch, deadline)
                    return Response(payload, media_type=artifact.media_type,
                        headers={"Content-Disposition": 'attachment; filename="' + artifact.filename + '"'})
                elif action == "download-business":
                    lang = data.get("template_language")
                    require(lang in BUSINESS_LABELS and data["filename"] in BUSINESS_FILES, 404)
                    biz_export = item.business_exports.get(lang)
                    require(biz_export is not None and data["revision"] == item.ref.revision, 409)
                    payload = item.workflow.download_business(
                        item.ref, template_language=lang, filename=data["filename"],
                        manifest_sha256=biz_export.manifest_sha256,
                    )
                    require(0 < len(payload) <= ARTIFACT_LIMIT, 503, "response_limit")
                    artifact = next(a for a in biz_export.artifacts if a.filename == data["filename"])
                    self._live(item, epoch, deadline)
                    return Response(payload, media_type=artifact.media_type,
                        headers={"Content-Disposition": 'attachment; filename="' + artifact.filename + '"'})
                else:
                    require(action == "review", 404)
            projection = item.workflow.review(item.ref)
            if action == "review":
                item.view, item.digest = secrets.token_hex(16), projection.review_snapshot_sha256
            value = {"document": item.selector, "revision": item.ref.revision, "state": projection.state,
                     "synthetic_draft": True, "filing_ready": False, "claims_runtime_enabled": False}
            if action == "review":
                value.update(view_id=item.view, originals=review_documents(projection.originals),
                             claims_review_required=projection.claims_review_required)
            if action == "render":
                value["artifacts"] = [{"filename": a.filename, "media_type": a.media_type,
                    "size_bytes": a.size_bytes, "sha256": a.sha256} for a in item.export.artifacts]
            if action == "render-business":
                lang = data["template_language"]
                biz_export = item.business_exports[lang]
                unfrozen_originals = review_documents(projection.originals)
                missing_items = unfrozen_originals.get("structured_analysis", {}).get("missing_information", [])
                dossier_rev = item.precommit.dossier_revision if item.precommit is not None else 0
                value.update(
                    template_language=biz_export.template_language,
                    translation_status=biz_export.translation_status,
                    prior_art=biz_export.prior_art,
                    prior_art_dossier_recorded=dossier_rev >= 1,
                    prior_art_dossier_revision=dossier_rev,
                    prior_art_limitation_notice=(
                        "Exported business documents do not consume the precommit manual prior-art dossier "
                        "(renderer prior_art=NOT_PROVIDED); search completeness and patentability are NOT verified."
                    ),
                    figure_fidelity=biz_export.figure_fidelity,
                    claims_review_required=projection.claims_review_required,
                    missing_information_count=len(missing_items),
                    artifacts=[{"filename": a.filename, "media_type": a.media_type,
                        "size_bytes": a.size_bytes, "sha256": a.sha256} for a in biz_export.artifacts],
                )
            body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
            limit = REVIEW_LIMIT if action == "review" else 16384 if action == "render-business" else 8192
            require(len(body) <= limit, 503, "response_limit")
            self._live(item, epoch, deadline)
            return Response(body, media_type="application/json", status_code=201 if action == "intake" else 200)
        except Exception as exc:
            if not self._allowed(item, epoch, deadline):
                return JSONResponse({"error": {"code": "authority_revoked"}}, status_code=401)
            code = getattr(exc, "code", "")
            if isinstance(exc, PrecommitError):
                if action == "precommit-intake" or exc.status >= 500:
                    self.revoke(item.owner)
                return JSONResponse({"error": {"code": exc.code}}, status_code=exc.status)
            if isinstance(exc, (PriorArtError, ConsentError, AssetInspectionError)):
                if action == "precommit-intake":
                    self.revoke(item.owner)
                status = 409 if getattr(exc, "code", "") in {
                    "SOURCE_UNAVAILABLE_OR_CHANGED", "STALE_DOSSIER_REVISION", "STALE_SOURCE_REVISION",
                    "SOURCE_REVISION_CONFLICT", "HUMAN_STOPPED", "HUMAN_DECISION_REQUIRED",
                    "CLASSIFICATION_REQUIRED",
                } else 400 if getattr(exc, "code", "").startswith(("INVALID_", "FUTURE_", "DUPLICATE_", "REFERENCES_")) else 503
                return JSONResponse({"error": {"code": getattr(exc, "code", "precommit_rejected").lower()}}, status_code=status)
            if isinstance(exc, BridgeError):
                if action in {"intake", "precommit-intake"} or exc.status >= 500:
                    self.revoke(item.owner)
                return JSONResponse({"error": {"code": exc.code}}, status_code=exc.status)
            retryable = {"REVIEW_REQUIRED", "CLAIMS_REVIEW_REQUIRED", "INVALID_STATE", "REVIEW_MISMATCH"}
            if action in {"intake", "precommit-intake"} or code not in retryable:
                self.revoke(item.owner)
            return JSONResponse({"error": {"code": "document_unavailable"}},
                                status_code=409 if code in retryable else 503)
        finally:
            try:
                if not self._allowed(item, epoch, deadline):
                    self.revoke(item.owner)
                self._reap()
            finally:
                self.capacity.release()

    def _allowed(self, item, epoch, deadline):
        try:
            self._live(item, epoch, deadline)
            return True
        except Exception:
            return False


def admit(filename, media_type, body):
    identity = (filename, media_type, len(body), hashlib.sha256(body).hexdigest())
    require(any(identity == pin[:4] for pin in PINS), 415, "source_not_admitted")
