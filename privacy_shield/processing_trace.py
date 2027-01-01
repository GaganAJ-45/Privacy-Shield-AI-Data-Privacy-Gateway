"""Request-local, content-free observations of the synchronous privacy pipeline."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import perf_counter_ns

# Redaction starts with source-span checks and encloses entity matching.
STAGE_IDS = (
    "detection", "redaction", "entity_matching", "privacy_validation",
    "ai_generation", "restoration",
)
OUTCOMES = {"completed", "failed", "not_reached", "unknown"}
_current = ContextVar("processing_trace", default=None)


def public_stages(value):
    """Rebuild from an exact metadata allowlist; never serialize arbitrary objects."""
    if not isinstance(value, list) or len(value) != len(STAGE_IDS):
        return None
    result = []
    for row in value:
        if (not isinstance(row, dict) or not isinstance(row.get("stage"), str)
                or row["stage"] not in STAGE_IDS or not isinstance(row.get("outcome"), str)
                or row["outcome"] not in OUTCOMES):
            return None
        clean = {"stage": row["stage"], "outcome": row["outcome"]}
        duration = row.get("duration_ms")
        if type(duration) is int and duration >= 0:
            clean["duration_ms"] = duration
        result.append(clean)
    return result if len({r["stage"] for r in result}) == len(STAGE_IDS) else None


class _Trace:
    def __init__(self):
        self.rows = {stage: {"stage": stage, "outcome": "not_reached"} for stage in STAGE_IDS}
        self.order = []
        self.failures = 0

    def snapshot(self):
        order = self.order + [stage for stage in STAGE_IDS if stage not in self.order]
        return [dict(self.rows[stage]) for stage in order]


@contextmanager
def processing_stage(stage):
    trace = _current.get()
    if trace is None:
        yield
        return
    row = trace.rows[stage]
    if stage not in trace.order:
        trace.order.append(stage)
    row["outcome"] = "unknown"
    start, failures = perf_counter_ns(), trace.failures
    try:
        yield
    except Exception:
        # A failed nested matcher interrupts redaction; it does not establish
        # a second independent redaction failure or successful completion.
        row["outcome"] = "unknown" if trace.failures > failures else "failed"
        trace.failures += 1
        raise
    else:
        row["outcome"] = "completed"
    finally:
        row["duration_ms"] = (perf_counter_ns() - start) // 1_000_000


def trace_pipeline(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        trace = _Trace()
        token = _current.set(trace)
        try:
            result = function(*args, **kwargs)
            result["pipeline_stages"] = trace.snapshot()
            return result
        except Exception as exc:
            # This attribute contains no exception text, arguments or locals.
            exc.pipeline_stages = trace.snapshot()
            raise
        finally:
            _current.reset(token)
    return wrapped
