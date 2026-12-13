"""A5: offline-only admission and accounting. No credential or network capability.

One trusted synthetic host owns one RuntimeGuard for the entire run. It supplies
current upload/custody identities, explicit grants and whole-request bounds.
No environment switch, persistent state, or cross-process spending guarantee.
"""
from __future__ import annotations

import json
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Callable

from backend.app.core.config import (
    OPENAI_DEFAULT_MAX_OUTPUT_TOKENS, OPENAI_DRAFT_MAX_OUTPUT_TOKENS,
    OPENAI_DRAFT_MAX_RETRIES, OPENAI_DRAFT_MODEL, OPENAI_EXTRACTION_MODEL, OPENAI_MAX_RETRIES,
)
from backend.app.services.confidentiality import OfflineConfidentialityGate, SourceRevision
from backend.app.services.custody_review import freeze_originals, review_documents

ANALYSIS = "SCIENTIFIC_ANALYSIS"
DRAFT = "DRAFT_GENERATION"
DESTINATION = "OFFLINE_MOCK"
POLICY = {
    ANALYSIS: ("upload", OPENAI_EXTRACTION_MODEL, OPENAI_MAX_RETRIES, OPENAI_DEFAULT_MAX_OUTPUT_TOKENS),
    DRAFT: ("custody", OPENAI_DRAFT_MODEL, OPENAI_DRAFT_MAX_RETRIES, OPENAI_DRAFT_MAX_OUTPUT_TOKENS),
}


class Denied(RuntimeError):
    """Only fixed internal reason codes may cross the guard boundary."""


def _reason(error: BaseException) -> str:
    if type(error) is Denied and len(error.args) == 1 and type(error.args[0]) is str:
        if error.args[0] in ("disabled", "source", "consent", "policy", "bound", "pricing",
                             "budget", "accounting", "payload", "usage", "transport", "attempts", "audit"):
            return error.args[0]
    return "timeout" if isinstance(error, TimeoutError) else "unavailable"


@dataclass(frozen=True, slots=True)
class Units:
    requests: int = 0
    tokens: int = 0
    micro_usd: int = 0

    def valid(self) -> bool:
        return all(type(x) is int and x >= 0 for x in (self.requests, self.tokens, self.micro_usd))

    def plus(self, other: Units, count: int = 1) -> Units:
        return Units(self.requests + count * other.requests,
                     self.tokens + count * other.tokens,
                     self.micro_usd + count * other.micro_usd)


@dataclass(frozen=True, slots=True)
class MockPrice:
    model: str
    version: str
    input_per_thousand: int   # synthetic micro-USD
    output_per_thousand: int

    def quote(self, inputs: int, outputs: int) -> Units:
        if self.version != "synthetic-v1" or not all(
            type(v) is int and v > 0 for v in (self.input_per_thousand, self.output_per_thousand)
        ):
            raise Denied("pricing")
        cost = inputs * self.input_per_thousand + outputs * self.output_per_thousand
        return Units(1, inputs + outputs, (cost + 999) // 1000)


@dataclass(frozen=True, slots=True)
class Binding:
    source: SourceRevision
    owner: str
    stage: str
    # Trusted offline fixture bound including prompt, schema, input and overhead.
    input_bound: int
    destination: str = DESTINATION


@dataclass(frozen=True, slots=True)
class MockTransport:
    """Closed script of offline outcomes. No arbitrary SDK client or send callback."""

    outcomes: tuple[Any, ...]
    calls: list[dict] = field(default_factory=list, init=False, repr=False)

    def create(self, dispatch: Callable[[], dict], *, timeout: float, max_retries: int) -> Any:
        # Simulate the SDK boundary only. One logical invocation. A scripted
        # timeout may precede another attempt. Never retry in application code.
        if (type(self.outcomes) is not tuple or not 1 <= len(self.outcomes) <= max_retries + 1
                or type(timeout) not in (float, int) or not 0 < timeout < float("inf")):
            raise Denied("transport")
        for index, outcome in enumerate(self.outcomes):
            self.calls.append(dispatch())
            if isinstance(outcome, TimeoutError) and index + 1 < len(self.outcomes):
                continue
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        raise Denied("transport")


def _utc() -> datetime:
    return datetime.now(timezone.utc)


def _scope(binding: Binding, request: dict) -> dict:
    return {"request": request, "stage": binding.stage, "input_bound": binding.input_bound}


def _usage(response: Any, binding: Binding, request: dict) -> tuple[int, int]:
    usage = response.get("usage") if type(response) is dict else getattr(response, "usage", None)
    if type(usage) is not dict:
        raise Denied("usage")
    inputs, outputs, total = (usage.get(k) for k in ("input_tokens", "output_tokens", "total_tokens"))
    if (not all(type(x) is int and x >= 0 for x in (inputs, outputs, total))
            or inputs == 0 or total != inputs + outputs or inputs > binding.input_bound
            or outputs > request["max_output_tokens"]):
        raise Denied("usage")
    return inputs, outputs


class RuntimeGuard:
    """Single-run ledger. Serialize policy changes and dispatch, never transport I/O."""

    def __init__(self, *, limits: Units = Units(), price: MockPrice | None = None,
                 authorizer=None, clock: Callable[[], datetime] = _utc,
                 mock_enabled: bool = False) -> None:
        self._lock = RLock()
        self._active = mock_enabled is True
        self._limits, self._price = limits, price
        self._held = self._spent = Units()
        self._sequence = 0
        self._audit = deque(maxlen=1024)
        self._current: dict[str, Binding] = {}
        # The gate is private. All writers use the same outer lock as dispatch.
        self._gate = OfflineConfidentialityGate(authorizer=authorizer, clock=clock)

    @property
    def totals(self) -> tuple[Units, Units]:
        with self._lock:
            return self._spent, self._held

    @property
    def events(self) -> tuple[dict, ...]:
        with self._lock:
            return tuple(event.copy() for event in self._audit)

    def _record(self, op: int, attempt: int, event: str, reason: str = "") -> None:
        try:
            now = _utc()
            self._audit.append(dict(operation=op, attempt=attempt, event=event, reason=reason,
                                    utc=now.astimezone(timezone.utc).isoformat(),
                                    spent=self._spent, held=self._held))
        except Exception:
            self._active = False
            raise Denied("audit") from None

    def stop(self) -> None:
        with self._lock:
            self._active = False
            self._record(0, 0, "stop")

    def classify(self, binding: Binding, *, actor: str, classification: str) -> None:
        with self._lock:
            self._gate.classify(binding.source, owner=binding.owner, actor=actor,
                                classification=classification, context="offline_mock")
            self._current[binding.source.document_id] = binding

    def revoke(self, binding: Binding, *, actor: str) -> None:
        with self._lock:
            self._gate.revoke(binding.source, owner=binding.owner, actor=actor, context="offline_mock")

    def grant(self, binding: Binding, purpose: str, request: dict, *, actor: str,
              expires_at: datetime) -> None:
        with self._lock:
            if self._current.get(binding.source.document_id) != binding:
                raise Denied("source")
            self._gate.grant(binding.source, _scope(binding, request), owner=binding.owner,
                             destination=binding.destination, purpose=purpose, actor=actor,
                             context="offline_mock", expires_at=expires_at)

    def _authorize(self, binding: Binding, purpose: str, request: dict) -> None:
        if type(binding) is not Binding or not self._active:
            raise Denied("disabled")
        if (self._current.get(binding.source.document_id) != binding
                or binding.destination != DESTINATION or binding.stage != POLICY[purpose][0]):
            raise Denied("source")
        decision = self._gate.check(binding.source, _scope(binding, request), owner=binding.owner,
                                    destination=DESTINATION, purpose=purpose)
        if decision.allowed is not True or not self._active:
            raise Denied("consent")

    def _reserve(self, binding: Binding, purpose: str, request: dict, retries: int) -> Units:
        self._authorize(binding, purpose, request)
        _, model, ceiling, max_output = POLICY[purpose]
        if (type(retries) is not int or retries != ceiling or ceiling != 2
                or type(self._price) is not MockPrice or self._price.model != model
                or request["model"] != model):
            raise Denied("policy")
        payload = json.loads(request["input"])
        metadata = (payload if purpose == ANALYSIS else payload["source_analysis"])["document_metadata"]
        if (metadata["document_id"] != binding.source.document_id
                or metadata["sha256"] != binding.source.source_sha256):
            raise Denied("source")
        outputs = request["max_output_tokens"]
        if (any(type(n) is not int or n <= 0 for n in (binding.input_bound, outputs))
                or outputs > max_output):
            raise Denied("bound")
        unit = self._price.quote(binding.input_bound, outputs)
        proposed = self._held.plus(unit, retries + 1)
        self._check_budget(proposed)
        self._held = proposed
        return unit

    def _check_budget(self, proposed: Units) -> None:
        if (type(self._limits) is not Units or not self._limits.valid()
                or not self._held.valid() or not self._spent.valid()
                or not self._limits.plus(self._spent, -1).plus(proposed, -1).valid()):
            raise Denied("budget")

    def invoke(self, binding: Binding, purpose: str, request: dict,
               lookup: Callable[[], MockTransport], *, timeout: float, max_retries: int) -> Any:
        with self._lock:
            self._sequence += 1
            op = self._sequence
            try:
                if type(request) is not dict or type(purpose) is not str:
                    raise Denied("policy")
                frozen = freeze_originals(request)
                snapshot = review_documents(frozen)
                price = self._price
                unit = self._reserve(binding, purpose, snapshot, max_retries)
            except Exception as exc:
                self._record(op, 0, "deny", _reason(exc))
                raise Denied("admission") from None

        attempts = 0
        closed = False

        def dispatch() -> dict:
            nonlocal attempts
            with self._lock:
                if closed or attempts >= max_retries + 1:
                    raise Denied("attempts")
                try:
                    # Compare JSON scalar types too (Python equates False and 0).
                    current = review_documents(freeze_originals(request))
                    if json.dumps(current) != json.dumps(snapshot):
                        raise Denied("payload")
                except Exception:
                    raise Denied("payload") from None
                self._authorize(binding, purpose, snapshot)
                self._check_budget(self._held)
                if self._price is not price or not self._held.plus(unit, -1).valid():
                    self._active = False
                    raise Denied("accounting")
                self._record(op, attempts + 1, "dispatch", "retry" if attempts else "initial")
                # Commit the full amount before the attempt leaves admission.
                # Errors, timeouts and cancellations keep this charge.
                self._held = self._held.plus(unit, -1)
                self._spent = self._spent.plus(unit)
                attempts += 1
            return review_documents(frozen)

        try:
            with self._lock:
                self._record(op, 0, "reserve")
                self._authorize(binding, purpose, snapshot)
                transport = lookup()
            if type(transport) is not MockTransport:
                raise Denied("transport")
            response = transport.create(dispatch, timeout=timeout, max_retries=max_retries)
            with self._lock:
                closed = True
                try:
                    inputs, outputs = _usage(response, binding, snapshot)
                    if self._price is not price:
                        raise Denied("pricing")
                    actual = price.quote(inputs, outputs)
                    if not attempts or not unit.plus(actual, -1).valid():
                        raise Denied("accounting")
                except Exception:
                    self._active = False
                    raise Denied("usage") from None
                # Only the final, confirmed attempt can release its excess.
                self._record(op, attempts, "settle")
                self._spent = self._spent.plus(unit, -1).plus(actual)
            return response
        except BaseException as exc:
            with self._lock:
                closed = True
                self._record(op, attempts, "failed" if attempts else "deny", _reason(exc))
            raise
        finally:
            with self._lock:
                self._held = self._held.plus(unit, -(max_retries + 1 - attempts))
                self._record(op, attempts, "release")


def guarded_response(guard: RuntimeGuard | None, binding: Binding | None, *args, **kwargs):
    if not issubclass(type(guard), RuntimeGuard) or type(binding) is not Binding:
        logging.getLogger(__name__).warning("offline_guard_denied")
        raise Denied("disabled")
    return guard.invoke(binding, *args, **kwargs)
