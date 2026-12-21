"""A5 acceptance. Synthetic scripts only, with a process-wide egress tripwire."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from unittest.mock import Mock, patch

import pytest

from backend.app.core.config import OPENAI_EXTRACTION_MODEL
from backend.app.services.confidentiality import ConsentError, SourceRevision
from backend.app.services.runtime_api_guard import (
    ANALYSIS, DRAFT, Binding, Denied, MockPrice, MockTransport, RuntimeGuard, Units, guarded_response,
)
from tests.e2e.provider_tripwire import ProviderTripwire

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)
EXPIRES = NOW + timedelta(minutes=1)
PRICE = MockPrice(OPENAI_EXTRACTION_MODEL, "synthetic-v1", 5, 11)
LIMIT = Units(3, 450, 6)
FULL = Units(1, 150, 2)
ACTUAL = Units(1, 75, 1)
OWNER = "owner_CANARY"
OK = {"usage": {"input_tokens": 50, "output_tokens": 25, "total_tokens": 75},
      "output_text": "response_CANARY", "id": "receipt_CANARY"}


@pytest.fixture(autouse=True)
def offline():
    with ProviderTripwire() as wire:
        yield
        wire.assert_no_unexpected_activity()


def ledger(limits=LIMIT, price=PRICE, clock=lambda: NOW, enabled=True):
    return RuntimeGuard(limits=limits, price=price, mock_enabled=enabled, clock=clock,
                        authorizer=lambda action: action.actor == action.owner == OWNER)


def permit(guard, purpose=ANALYSIS, document="doc_CANARY", bound=100, **changes):
    source = SourceRevision(document, "a" * 64, 1)
    binding = Binding(source, OWNER, "upload" if purpose == ANALYSIS else "custody", bound)
    body = {"document_metadata": {"document_id": document, "sha256": source.source_sha256}}
    request = dict(model=PRICE.model, max_output_tokens=50, instructions="prompt_CANARY",
                   input=json.dumps(body if purpose == ANALYSIS else {"source_analysis": body}),
                   text={"schema": "schema_CANARY"}, store=False, stream=False, background=False)
    request.update(changes)
    guard.classify(binding, actor=OWNER, classification="PUBLIC")
    guard.grant(binding, purpose, request, actor=OWNER, expires_at=EXPIRES)
    return binding, purpose, request


def send(guard, call, transport):
    return guard.invoke(*call, lambda: transport, timeout=180, max_retries=2)


def deny_before_lookup(guard, call, retries=2):
    lookup = Mock()
    before = guard.totals
    with pytest.raises(Denied):
        guard.invoke(*call, lookup, timeout=180, max_retries=retries)
    lookup.assert_not_called()
    assert before == guard.totals


@pytest.mark.parametrize("limits", [
    None, Units(), Units(2, 450, 6), Units(3, 449, 6), Units(3, 450, 5),
    Units(True, 450, 6), Units(3, 450.0, 6), Units(3, 450, -1),
])
def test_caps_are_atomic(limits):
    guard = ledger(limits)
    deny_before_lookup(guard, permit(guard))
    assert guard.events[-1]["reason"] == "budget"


@pytest.mark.parametrize("price", [
    None, replace(PRICE, version="unknown"), replace(PRICE, model="unknown"),
    replace(PRICE, input_per_thousand=True), replace(PRICE, output_per_thousand=0),
])
def test_unknown_price(price):
    guard = ledger(price=price)
    deny_before_lookup(guard, permit(guard))


def test_default_stop_and_transport_boundary():
    guard = ledger()
    call = permit(guard)
    deny_before_lookup(RuntimeGuard(), call)
    disabled = ledger(enabled=False)
    deny_before_lookup(disabled, permit(disabled))
    with pytest.raises(ConsentError):
        RuntimeGuard().classify(call[0], actor=OWNER, classification="PUBLIC")
    deny_before_lookup(guard, call, retries=3)
    client = Mock()
    with pytest.raises(Denied):
        send(guard, call, client)
    assert not client.mock_calls
    excessive = MockTransport((TimeoutError(),) * 4)
    with pytest.raises(Denied):
        send(guard, call, excessive)
    assert not excessive.calls
    guard.stop()
    deny_before_lookup(guard, call)
    assert guard.totals == (Units(), Units())


def test_binding_and_exact_scope():
    guard = ledger()
    binding, purpose, request = permit(guard)
    for mismatch in (
        replace(binding, owner="other"), replace(binding, stage="precommit"),
        replace(binding, destination="other"), replace(binding, input_bound=99),
        replace(binding, source=replace(binding.source, document_id="other")),
        replace(binding, source=replace(binding.source, revision=2)),
        replace(binding, source=replace(binding.source, source_sha256="b" * 64)),
    ):
        deny_before_lookup(guard, (mismatch, purpose, request))
    deny_before_lookup(guard, (binding, DRAFT, request))
    for field, value in (("model", "other"), ("input", "{}"), ("instructions", "other"),
                         ("text", {}), ("store", True), ("max_output_tokens", 49)):
        deny_before_lookup(guard, (binding, purpose, {**request, field: value}))
    # Classification alone, even with a matching numeric epoch, grants nothing.
    epoch = replace(binding, stage="precommit")
    guard.classify(epoch, actor=OWNER, classification="PUBLIC")
    guard.grant(epoch, DRAFT, request, actor=OWNER, expires_at=EXPIRES)
    deny_before_lookup(guard, (epoch, DRAFT, request))
    guard.classify(binding, actor=OWNER, classification="PUBLIC")
    deny_before_lookup(guard, (binding, purpose, request))
    with pytest.raises(ConsentError):
        guard.grant(binding, purpose, request, actor="other", expires_at=EXPIRES)


@pytest.mark.parametrize("changes", [
    {"max_output_tokens": 48_001}, {"bound": True}, {"bound": 0}, {"max_output_tokens": 0}, {"max_output_tokens": 50.0},
    {"model": "unknown"}, {"input": "{}"},
    {"input": json.dumps({"document_metadata": {"document_id": "doc_CANARY", "sha256": "b" * 64}})},
])
def test_even_granted_invalid_requests_deny(changes):
    guard = ledger()
    deny_before_lookup(guard, permit(guard, **changes))


@pytest.mark.parametrize("retries", [0, 1, 2])
def test_exact_fit_ceil_and_single_settlement(retries):
    guard = ledger()
    call = permit(guard)
    transport = MockTransport((TimeoutError(),) * retries + (OK,))
    create = MockTransport.create
    callbacks = []

    def capture(client, dispatch, **kwargs):
        callbacks.append(dispatch)
        return create(client, dispatch, **kwargs)

    with patch.object(MockTransport, "create", capture):
        assert send(guard, call, transport) == OK
    with pytest.raises(Denied):
        callbacks[0]()
    assert transport.calls == [call[2]] * (1 + retries)
    assert transport.calls[0] is not call[2]
    assert guard.totals == (ACTUAL.plus(FULL, retries), Units())
    assert PRICE.quote(200, 0).micro_usd == 1
    assert PRICE.quote(201, 0).micro_usd == 2
    assert [e["event"] for e in guard.events] == (
        ["reserve"] + ["dispatch"] * (retries + 1) + ["settle", "release"])
    assert guard.events[0]["held"] == LIMIT
    deny_before_lookup(guard, call)


@pytest.mark.parametrize("error", [TimeoutError(), asyncio.CancelledError(), RuntimeError()])
def test_uncertain_cost_never_refunded(error):
    guard = ledger()
    call = permit(guard)
    transport = MockTransport((TimeoutError(), TimeoutError(), error))
    with pytest.raises(type(error)):
        send(guard, call, transport)
    assert len(transport.calls) == 3
    assert guard.totals == (LIMIT, Units())
    deny_before_lookup(guard, call)


@pytest.mark.parametrize("usage", [
    None, {}, (True, 25, 26), (50, -1, 49), (51, 25, 75), (101, 1, 102), (1, 51, 52),
])
def test_unknown_or_overbound_usage_stops_run(usage):
    guard = ledger(Units(10, 2000, 100))
    call = permit(guard)
    if isinstance(usage, tuple):
        usage = dict(zip(("input_tokens", "output_tokens", "total_tokens"), usage))
    with pytest.raises(Denied):
        send(guard, call, MockTransport((TimeoutError(), {"usage": usage})))
    assert guard.totals == (FULL.plus(FULL), Units())
    deny_before_lookup(guard, call)


@pytest.mark.parametrize("after", [0, 1])
@pytest.mark.parametrize("change", ["stop", "revoke", "revision", "expire", "clock", "payload", "budget", "price"])
def test_recheck_at_each_dispatch(change, after):
    now = NOW
    guard = ledger(clock=lambda: now)
    call = permit(guard)
    binding, _, request = call
    transport = MockTransport((TimeoutError(), OK))
    create = MockTransport.create
    ready, resume = Barrier(2, timeout=5), Barrier(2, timeout=5)

    def pause(client, dispatch, **kwargs):
        def attempt():
            if len(client.calls) == after:
                ready.wait()
                resume.wait()
            return dispatch()
        return create(client, attempt, **kwargs)

    with patch.object(MockTransport, "create", pause), ThreadPoolExecutor(1) as executor:
        result = executor.submit(send, guard, call, transport)
        ready.wait()
        if change == "stop":
            guard.stop()
        elif change == "revoke":
            guard.revoke(binding, actor=OWNER)
        elif change == "revision":
            updated = replace(binding, source=replace(binding.source, revision=2))
            guard.classify(updated, actor=OWNER, classification="PUBLIC")
        elif change == "payload":
            request["store"] = 0
        elif change == "budget":
            guard._limits = None
        elif change == "price":
            guard._price = None
        else:
            now = EXPIRES if change == "expire" else None
        resume.wait()
        with pytest.raises(Denied):
            result.result()
    assert len(transport.calls) == after
    assert guard.totals == (Units().plus(FULL, after), Units())


def test_two_stages_compete_for_last_hold_and_reuse_released_capacity():
    # Only one three-attempt hold fits, then a second fits after early success.
    limits = LIMIT.plus(ACTUAL)
    guard = ledger(limits)
    calls = [permit(guard, ANALYSIS, "first"), permit(guard, DRAFT, "second")]
    create = MockTransport.create
    start = Barrier(2, timeout=5)
    denied = Event()

    def wait_for_loser(client, dispatch, **kwargs):
        assert denied.wait(5)
        assert guard.totals == (Units(), LIMIT)
        return create(client, dispatch, **kwargs)

    def compete(call):
        start.wait()
        try:
            send(guard, call, MockTransport((OK,)))
            return True
        except Denied:
            denied.set()
            return False

    with patch.object(MockTransport, "create", wait_for_loser), ThreadPoolExecutor(2) as executor:
        winners = list(executor.map(compete, calls))
    assert sorted(winners) == [False, True]
    assert send(guard, calls[winners.index(False)], MockTransport((OK,))) == OK
    assert guard.totals == (ACTUAL.plus(ACTUAL), Units())
    for event in guard.events:
        assert limits.plus(event["spent"], -1).plus(event["held"], -1).valid()


@pytest.mark.parametrize("failure", ["dispatch", "settle"])
def test_audit_unavailable_disables_admission(failure):
    guard = ledger(Units(10, 2000, 100))
    call = permit(guard)
    transport = MockTransport((OK,))
    audit = guard._audit

    class Broken:
        def append(self, event):
            if event["event"] == failure:
                raise RuntimeError("CANARY")
            audit.append(event)

    with patch.object(guard, "_audit", Broken()), pytest.raises(Denied, match="audit"):
        send(guard, call, transport)
    assert guard.totals == (FULL if failure == "settle" else Units(), Units())
    assert len(transport.calls) == int(failure == "settle")
    deny_before_lookup(guard, call)


def test_redacted_events_and_errors(caplog):
    guard = ledger(Units(10, 2000, 100))
    call = permit(guard, instructions="path_CANARY key_CANARY prompt_CANARY")
    send(guard, call, MockTransport((OK,)))
    guard.grant(*call, actor=OWNER, expires_at=EXPIRES)
    with pytest.raises(Denied) as caught:
        send(guard, call, MockTransport(({"usage": {"input_tokens": "CANARY"}},)))
    guard.stop()
    output = caplog.text + repr(guard.events) + str(caught.value)
    assert "CANARY" not in output and "a" * 64 not in output
    assert guard.events[-3]["reason"] == "usage"
    assert guard.events[-1]["event"] == "stop"


def test_stop_during_lookup():
    guard = ledger()
    call = permit(guard)
    entered, resume = Event(), Event()
    transport = MockTransport((OK,))

    def lookup():
        entered.set()
        assert resume.wait(10)
        return transport

    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(guard.invoke, *call, lookup, timeout=180, max_retries=2)
        try:
            assert entered.wait(5)
            pool.submit(guard.stop).result(timeout=5)
        finally:
            resume.set()
        with pytest.raises(Denied):
            pending.result()
    assert [e["event"] for e in guard.events] == ["reserve", "stop", "deny", "release"]
    assert not transport.calls and guard.totals == (Units(), Units())


def test_subclass_denied():
    class Substitute(RuntimeGuard):
        def invoke(self, *args, **kwargs):
            pytest.fail("subclass entered")

    with pytest.raises(Denied):
        guarded_response(Substitute(), *permit(ledger()), Mock(), timeout=180, max_retries=2)


@pytest.mark.parametrize("purpose", [ANALYSIS, DRAFT])
def test_single_use_grant(purpose):
    guard = ledger(LIMIT.plus(LIMIT))
    call = permit(guard, purpose)
    send(guard, call, MockTransport((TimeoutError(), OK)))
    deny_before_lookup(guard, call)
    guard.grant(*call, actor=OWNER, expires_at=EXPIRES)
    assert send(guard, call, MockTransport((OK,))) == OK


@pytest.mark.parametrize("field,value", [
    ("store", 0), ("background", True), ("stream", None), ("tools", []),
    ("conversation", None), ("previous_response_id", "CANARY"), ("retrieval", {}),
])
def test_no_retention_or_tools(field, value):
    guard = ledger()
    deny_before_lookup(guard, permit(guard, **{field: value}))


def test_clock_and_settlement_reason():
    guard = ledger()
    call = permit(guard)
    create = MockTransport.create

    def change_price(client, *args, **kwargs):
        response = create(client, *args, **kwargs)
        guard._price = None
        return response

    with patch.object(MockTransport, "create", change_price), pytest.raises(Denied):
        send(guard, call, MockTransport((OK,)))
    assert guard.events[-2]["reason"] == "pricing"
    assert all(event["utc"] == NOW.isoformat() for event in guard.events)
    assert guard.totals == (FULL, Units())


def test_concurrent_replay_and_grant_replacement():
    guard = ledger(LIMIT.plus(LIMIT))
    call = permit(guard)
    transport = MockTransport((OK,))
    entered, resume = Event(), Event()

    def lookup():
        entered.set()
        assert resume.wait(10)
        return transport

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(guard.invoke, *call, lookup, timeout=180, max_retries=2)
        try:
            assert entered.wait(5)
            deny_before_lookup(guard, call)
            guard.grant(*call, actor=OWNER, expires_at=EXPIRES)
            assert send(guard, call, MockTransport((OK,))) == OK
        finally:
            resume.set()
        with pytest.raises(Denied):
            pending.result()
    assert not transport.calls and guard.totals == (ACTUAL, Units())
    deny_before_lookup(guard, call)


def test_cancel_at_reserve_releases_hold():
    guard = ledger()
    call = permit(guard)
    record = guard._record

    def interrupt(op, attempt, event, *args, **kwargs):
        record(op, attempt, event, *args, **kwargs)
        if event == "reserve":
            raise asyncio.CancelledError()

    with patch.object(guard, "_record", interrupt), pytest.raises(asyncio.CancelledError):
        send(guard, call, MockTransport((OK,)))
    assert guard.totals == (Units(), Units())
    assert send(guard, call, MockTransport((OK,))) == OK
    assert guard.events[-3]["spent"] == FULL
    assert guard.events[-2]["spent"] == ACTUAL
