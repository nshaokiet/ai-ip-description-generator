"""P0-WEB-PRECOMMIT-001: bounded host-owned precommit state, bindings and validators.

Implements approved SL-D04A (host-owned multi-domain binding), SL-D05A (backend
paired-session principal) and TTL Option A (strict 1800s raw TTL; new expired
admissions denied, valid active C1 lease may complete). No transport, database,
or provider routes are defined here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import math
import re
import secrets
from typing import Any
from urllib.parse import unquote, urlsplit

from backend.app.services.confidentiality import (
    CLASSIFICATIONS,
    OfflineConfidentialityGate,
    SourceRevision,
)
from backend.app.services.custody_review import review_documents
from backend.app.services.document_assets import DocumentAssetManifest
from backend.app.services.document_parsing import compute_sha256
from backend.app.services.manual_prior_art import (
    INCOMPLETE_WARNING,
    UNVERIFIED_WARNING,
    ManualPriorArtWorkflow,
    ManualSearchRecord,
    PriorArtReference,
)
from backend.app.services.supported_draft_claims_validation import sha256_canonical

PRECOMMIT_CONTRACT_VERSION = "1.0.0"
PRECOMMIT_JSON_LIMIT = 128 * 1024
PRECOMMIT_VIEW_LIMIT = 128 * 1024
RAW_TTL_SECONDS = 1800
MAX_AUDIT_EVENTS = 128
MAX_SAFE_UINT = 2**53 - 1

INCOMPLETE_WARNING_CODE = "PRIOR_ART_INCOMPLETE"
UNVERIFIED_WARNING_CODE = "MANUAL_REFERENCES_UNVERIFIED"
KNOWN_WARNING_CODES = frozenset({INCOMPLETE_WARNING_CODE, UNVERIFIED_WARNING_CODE})

HEX32 = re.compile(r"[0-9a-f]{32}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
REQUEST_ID_RE = re.compile(r"[A-Za-z0-9_-]{8,128}\Z")

FORBIDDEN_CLIENT_KEYS = frozenset({
    "owner", "actor", "role", "roles", "project", "project_id",
    "timestamp", "recorded_at", "utc", "custody_token", "custody_id",
    "revision_token", "receipt", "publication_receipt", "principal",
    "session", "session_id", "deadline", "expiry", "expires_at",
    "upload_stamp", "entry_validator",
})


class PrecommitError(Exception):
    def __init__(self, status: int = 409, code: str = "precommit_rejected") -> None:
        super().__init__(code)
        self.status = status
        self.code = code


def require_precommit(condition: bool, status: int = 409, code: str = "precommit_rejected") -> None:
    if not condition:
        raise PrecommitError(status, code)


def validate_safe_uint(value: Any, *, min_value: int = 0) -> int:
    require_precommit(
        type(value) is int and min_value <= value <= MAX_SAFE_UINT,
        400, "invalid_input",
    )
    return value


def reject_forbidden_and_unknown_keys(data: Any, allowed_keys: frozenset[str] | set[str]) -> dict[str, Any]:
    require_precommit(type(data) is dict, 400, "invalid_input")
    for key in data:
        require_precommit(type(key) is str, 400, "invalid_input")
        if key in FORBIDDEN_CLIENT_KEYS:
            raise PrecommitError(400, "forbidden_authority_field")
        if key not in allowed_keys:
            raise PrecommitError(400, "unknown_field")
    return data


def sanitize_prior_art_url(url: Any) -> str:
    """SEC-INFO-01: strict https-only URL validation with percent-encoding/DEL check; never fetches."""
    require_precommit(type(url) is str, 400, "invalid_input")
    if url == "":
        return ""
    require_precommit(len(url.encode("utf-8")) <= 2048, 400, "invalid_source_url")
    if any(ord(c) < 32 or ord(c) == 127 or c.isspace() or c == "\\" for c in url):
        raise PrecommitError(400, "invalid_source_url")
    decoded = unquote(url)
    if any(ord(c) < 32 or ord(c) == 127 or c.isspace() or c == "\\" for c in decoded):
        raise PrecommitError(400, "invalid_source_url")
    try:
        parts = urlsplit(url)
    except ValueError:
        raise PrecommitError(400, "invalid_source_url") from None
    require_precommit(
        parts.scheme == "https"
        and parts.hostname is not None
        and parts.username is None
        and parts.password is None
        and parts.port in (None, 443),
        400, "invalid_source_url",
    )
    return url


def project_asset_metadata(manifest: DocumentAssetManifest) -> tuple[dict[str, Any], str]:
    """Byte-safe metadata projection: discards all raw image bytes and retains approved metadata only."""
    assets = [
        {
            "media_member": asset.media_member,
            "sha256": asset.sha256,
            "format_hint": asset.format_hint,
            "locator_count": len(asset.locators),
            "status": asset.status,
            "byte_validation": asset.byte_validation,
        }
        for asset in manifest.assets
    ]
    projected = {
        "contract_version": manifest.contract_version,
        "document_id": manifest.document_id,
        "source_sha256": manifest.source_sha256,
        "status": manifest.status,
        "redraw_implemented": manifest.redraw_implemented,
        "warnings": list(manifest.warnings),
        "asset_count": len(assets),
        "assets": assets,
        "caption_count": len(manifest.captions),
        "text_reference_count": len(manifest.text_references),
        "table_count": len(manifest.tables),
    }
    return projected, sha256_canonical(projected)


@dataclass(frozen=True, slots=True)
class UploadStamp:
    """Immutable server-only upload stamp bound to ingress monotonic start and process generation."""
    document_id: str
    registered_sha256: str
    size_bytes: int
    media_type: str
    file_name: str
    page_count: int | None
    ingress_started_monotonic: float
    expiry_monotonic: float
    process_generation: str
    recorded_at_utc: str


@dataclass(slots=True)
class PrecommitDecision:
    """Server-only decision bound to exact multi-domain binding digest."""
    selector: str
    choice: str
    binding_digest: str
    warning_codes: tuple[str, ...]
    actor_ref: str
    recorded_at_utc: str
    expiry_monotonic: float
    consumed: bool = False


@dataclass(slots=True)
class CommitAttempt:
    """Bounded server-only commit reservation and execution state."""
    request_id: str
    decision_selector: str
    binding_digest: str
    state: str = "RESERVED"  # RESERVED | RUNNING | COMMITTED | DENIED | QUARANTINED
    error_code: str | None = None


@dataclass
class PrecommitState:
    """Bounded host-owned precommit state for one owned document."""
    process_generation: str
    stamp: UploadStamp
    confidentiality: OfflineConfidentialityGate
    prior_art: ManualPriorArtWorkflow
    asset_metadata: dict[str, Any]
    asset_digest: str
    last_monotonic: float
    last_utc: datetime
    classification: str | None = None
    classification_epoch: int = 0
    confidentiality_digest: str = field(default_factory=lambda: "0" * 64)
    dossier_revision: int = 0
    dossier_digest: str = field(default_factory=lambda: "0" * 64)
    dossier_content: dict[str, Any] | None = None
    latest_decision_event_seq: int = 0
    latest_decision_event_sha256: str = field(default_factory=lambda: "0" * 64)
    latest_decision_choice: str | None = None
    presentation_revision: int = 1
    view_selector: str = field(default_factory=lambda: secrets.token_hex(16))
    authority_epoch: int = 0
    approval_nonce: str = field(default_factory=lambda: secrets.token_hex(16))
    active_decision: PrecommitDecision | None = None
    commit_attempt: CommitAttempt | None = None
    audit_log: list[dict[str, Any]] = field(default_factory=list)

    def check_clock(self, now_mono: float, now_utc: datetime) -> None:
        if (not isinstance(now_mono, (int, float)) or isinstance(now_mono, bool)
                or not math.isfinite(now_mono) or now_mono < 0 or now_mono < self.last_monotonic):
            raise PrecommitError(503, "clock_unavailable")
        if (not isinstance(now_utc, datetime) or now_utc.tzinfo is None
                or now_utc.utcoffset() is None):
            raise PrecommitError(503, "clock_unavailable")
        utc = now_utc.astimezone(timezone.utc)
        if utc < self.last_utc:
            raise PrecommitError(503, "clock_rollback")
        self.last_monotonic = float(now_mono)
        self.last_utc = utc

    def is_source_expired(self, now_mono: float) -> bool:
        return (not math.isfinite(now_mono) or now_mono < self.stamp.ingress_started_monotonic
                or now_mono >= self.stamp.expiry_monotonic)

    def check_source_fresh(self, now_mono: float, storage: Any, registry: Any) -> None:
        """TTL Option A + live storage/registry identity check (strict < expiry)."""
        if self.is_source_expired(now_mono):
            raise PrecommitError(409, "source_unavailable")
        storage.sweep_expired()
        record = registry.get(self.stamp.document_id)
        if (record is None or record.sha256 != self.stamp.registered_sha256
                or record.size_bytes != self.stamp.size_bytes
                or record.media_type != self.stamp.media_type):
            raise PrecommitError(409, "source_unavailable")
        path = storage.path_for(self.stamp.document_id)
        try:
            valid = (not path.is_symlink() and path.is_file()
                     and path.stat().st_size == self.stamp.size_bytes
                     and compute_sha256(path) == self.stamp.registered_sha256)
        except OSError:
            valid = False
        if not valid:
            raise PrecommitError(409, "source_unavailable")

    def binding_digest(self, owner: str, session_token_sha256: str) -> str:
        """SL-D04A: canonical host-owned multi-domain binding digest."""
        return sha256_canonical({
            "contract_version": PRECOMMIT_CONTRACT_VERSION,
            "process_generation": self.process_generation,
            "document_id": self.stamp.document_id,
            "registered_sha256": self.stamp.registered_sha256,
            "dossier_revision": self.dossier_revision,
            "dossier_digest": self.dossier_digest,
            "latest_decision_event_seq": self.latest_decision_event_seq,
            "latest_decision_event_sha256": self.latest_decision_event_sha256,
            "latest_decision_choice": self.latest_decision_choice,
            "asset_digest": self.asset_digest,
            "classification": self.classification,
            "classification_epoch": self.classification_epoch,
            "confidentiality_digest": self.confidentiality_digest,
            "owner": owner,
            "session_token_sha256": session_token_sha256,
            "authority_epoch": self.authority_epoch,
            "approval_nonce": self.approval_nonce,
        })

    def append_audit(self, event_type: str, owner: str, session_hash: str, now_utc: datetime, outcome: str) -> None:
        if len(self.audit_log) >= MAX_AUDIT_EVENTS:
            raise PrecommitError(503, "audit_capacity_reached")
        previous = self.audit_log[-1]["sha256"] if self.audit_log else "0" * 64
        seq = len(self.audit_log) + 1
        entry_body = {
            "sequence": seq,
            "event": event_type,
            "outcome": outcome,
            "actor_ref": hashlib.sha256(owner.encode()).hexdigest()[:16],
            "recorded_at_utc": now_utc.astimezone(timezone.utc).isoformat(),
            "binding_digest": self.binding_digest(owner, session_hash),
            "previous_sha256": previous,
        }
        entry_body["sha256"] = sha256_canonical(entry_body)
        self.audit_log.append(entry_body)

    def invalidate_decision(self, *, rotate_nonce: bool = True) -> None:
        self.active_decision = None
        self.authority_epoch += 1
        self.presentation_revision += 1
        self.view_selector = secrets.token_hex(16)
        if rotate_nonce:
            self.approval_nonce = secrets.token_hex(16)

    def required_warning_codes(self) -> tuple[str, ...]:
        if self.dossier_content is None:
            return ()
        codes = [UNVERIFIED_WARNING_CODE]
        manual = self.dossier_content.get("manual_search", {})
        if manual.get("status") == "INCOMPLETE":
            codes.append(INCOMPLETE_WARNING_CODE)
        return tuple(codes)

    def warning_messages(self) -> list[str]:
        if self.dossier_content is None:
            return []
        messages = [UNVERIFIED_WARNING]
        manual = self.dossier_content.get("manual_search", {})
        if manual.get("status") == "INCOMPLETE":
            messages.append(INCOMPLETE_WARNING)
        return messages

    def source_revision_for_confidentiality(self) -> SourceRevision:
        # Distinct precommit confidentiality revision (never a C1 custody revision).
        return SourceRevision(
            self.stamp.document_id,
            self.stamp.registered_sha256,
            self.classification_epoch + 1,
        )

    def parse_manual_search(self, data: dict[str, Any]) -> tuple[ManualSearchRecord, str]:
        allowed = {
            "expected_view_selector", "expected_presentation_revision",
            "expected_dossier_revision", "search_scope", "limitations",
            "search_terms", "status", "references", "reason",
        }
        reject_forbidden_and_unknown_keys(data, allowed)
        validate_safe_uint(data.get("expected_presentation_revision"), min_value=1)
        validate_safe_uint(data.get("expected_dossier_revision"), min_value=0)
        require_precommit(type(data.get("expected_view_selector")) is str, 400, "invalid_input")
        refs_raw = data.get("references", [])
        require_precommit(type(refs_raw) is list and len(refs_raw) <= 32, 400, "invalid_input")
        ref_allowed = {
            "reference_id", "kind", "citation", "source", "retrieved_on",
            "source_url", "relevant_passage", "similarities", "differences",
        }
        refs: list[PriorArtReference] = []
        for item in refs_raw:
            reject_forbidden_and_unknown_keys(item, ref_allowed)
            url = sanitize_prior_art_url(item.get("source_url", ""))
            refs.append(PriorArtReference(
                reference_id=item.get("reference_id", ""),
                kind=item.get("kind", ""),
                citation=item.get("citation", ""),
                source=item.get("source", ""),
                retrieved_on=item.get("retrieved_on", ""),
                source_url=url,
                relevant_passage=item.get("relevant_passage", ""),
                similarities=item.get("similarities", ""),
                differences=item.get("differences", ""),
            ))
        search = ManualSearchRecord(
            search_scope=data.get("search_scope", ""),
            limitations=data.get("limitations", ""),
            references=tuple(refs),
            search_terms=data.get("search_terms", ""),
            status=data.get("status", "INCOMPLETE"),
        )
        reason = data.get("reason", "")
        require_precommit(type(reason) is str and bool(reason.strip()), 400, "invalid_input")
        return search, reason

    def build_view(self, selector: str, owner: str, session_hash: str, *, committed_revision: int | None = None) -> dict[str, Any]:
        """Construct bounded PrecommitView; never includes custody revision before commit, image bytes, or secrets."""
        binding = self.binding_digest(owner, session_hash)
        commit_state = self.commit_attempt.state if self.commit_attempt is not None else "PREPARED"
        view: dict[str, Any] = {
            "contract_version": PRECOMMIT_CONTRACT_VERSION,
            "document": selector,
            "view_selector": self.view_selector,
            "presentation_revision": self.presentation_revision,
            "binding_digest": binding,
            "source": {
                "filename": self.stamp.file_name,
                "media_type": self.stamp.media_type,
                "size_bytes": self.stamp.size_bytes,
                "sha256": self.stamp.registered_sha256,
                "page_count": self.stamp.page_count,
                "ttl_seconds": RAW_TTL_SECONDS,
            },
            "classification": self.classification,
            "egress_enabled": False,
            "dossier": {
                "revision": self.dossier_revision,
                "digest": self.dossier_digest if self.dossier_revision > 0 else None,
                "content": review_documents(self.dossier_content) if self.dossier_content is not None else None,
                "latest_decision": self.latest_decision_choice,
                "latest_decision_sequence": self.latest_decision_event_seq,
                "required_warning_codes": list(self.required_warning_codes()),
                "warnings": self.warning_messages(),
            },
            "assets": self.asset_metadata,
            "decision": (
                {
                    "selector": self.active_decision.selector,
                    "choice": self.active_decision.choice,
                    "consumed": self.active_decision.consumed,
                    "acknowledged_warnings": list(self.active_decision.warning_codes),
                }
                if self.active_decision is not None
                else None
            ),
            "commit_state": commit_state,
            "synthetic_draft": True,
            "filing_ready": False,
            "claims_runtime_enabled": False,
        }
        if committed_revision is not None:
            view["custody_revision"] = committed_revision
        return view
