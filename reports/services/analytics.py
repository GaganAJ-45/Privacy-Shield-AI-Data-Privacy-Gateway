"""Request-local, best-effort metadata capture, independent of chat saving."""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter_ns

from django.db import transaction
from django.utils import timezone

from privacy_shield.events import Code, emit
from privacy_shield.exceptions import DetectionOrRedactionError

ENTITY_TYPES = frozenset({"PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "IN_PHONE_NUMBER",
    "IP_ADDRESS", "CREDIT_CARD", "IN_PAN", "IN_AADHAAR", "IN_GSTIN", "IN_BANK_ACCOUNT"})
_capture = ContextVar("analytics_counts", default=None)


def observe_detections(detections):
    """Copy only known category counts; never retain values or spans."""
    state = _capture.get()
    if state is None:
        return
    try:
        counts = Counter()
        for item in detections:
            kind = item.get("entity_type")
            if not isinstance(kind, str) or kind not in ENTITY_TYPES:
                return
            counts[kind] += 1
        state["counts"] = dict(counts)
    except Exception:
        # Analytics must never affect detection or its validation.
        pass


def record_once(*, user, request_id, timestamp, outcome, entity_counts, duration_ms):
    try:
        from reports.models import ProcessingRecord
        # A savepoint keeps database failures from poisoning surrounding transactions.
        with transaction.atomic():
            ProcessingRecord.objects.get_or_create(request_id=request_id, defaults={
                "user": user, "timestamp": timestamp, "outcome": outcome,
                "entity_counts": entity_counts, "duration_ms": duration_ms})
    except Exception:
        emit("error", "internal", code=Code.INTERNAL_SERVER_ERROR)


@contextmanager
def capture_processing(request):
    """Count accepted pipeline executions, including failed/blocked attempts.

    Client disconnects do not cancel server work. Timing excludes history and
    analytics writes. A process killed before completion cannot be recorded.
    """
    state = {"counts": None}
    token = _capture.set(state)
    started, timestamp = perf_counter_ns(), timezone.now()
    outcome = "failed"
    try:
        yield
        outcome = "successful"
    except DetectionOrRedactionError:
        outcome = "privacy-blocked"
        raise
    finally:
        _capture.reset(token)
        record_once(user=request.user, request_id=request.request_id, timestamp=timestamp,
                    outcome=outcome, entity_counts=state["counts"],
                    duration_ms=(perf_counter_ns() - started) // 1_000_000)
