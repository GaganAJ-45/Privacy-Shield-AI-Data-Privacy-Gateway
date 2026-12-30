"""Metadata-only request events. Free-form log messages are never formatted."""

import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from enum import StrEnum
from logging.handlers import RotatingFileHandler
from uuid import UUID


class Code(StrEnum):
    INVALID_INPUT = "INVALID_INPUT"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    CSRF_FAILED = "CSRF_FAILED"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    REGISTRATION_FAILED = "REGISTRATION_FAILED"
    PASSWORD_MISMATCH = "PASSWORD_MISMATCH"
    WEAK_PASSWORD = "WEAK_PASSWORD"
    INVALID_PHONE_NUMBER = "INVALID_PHONE_NUMBER"
    TERMS_NOT_ACCEPTED = "TERMS_NOT_ACCEPTED"
    RATE_LIMITED = "RATE_LIMITED"
    ACCESS_DENIED = "ACCESS_DENIED"
    DETECTION_FAILED = "DETECTION_FAILED"
    ENTITY_MATCHING_FAILED = "ENTITY_MATCHING_FAILED"
    REDACTION_FAILED = "REDACTION_FAILED"
    PRIVACY_CHECK_FAILED = "PRIVACY_CHECK_FAILED"
    AI_PROVIDER_FAILED = "AI_PROVIDER_FAILED"
    RESTORATION_FAILED = "RESTORATION_FAILED"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"


request_id = ContextVar("request_id", default=None)
STAGES = frozenset({"request", "validation", "detection", "matching", "redaction",
                    "privacy", "provider", "restoration", "internal", "registration",
                    "login", "logout", "session"})


class MetadataFormatter(logging.Formatter):
    def format(self, record):
        # Do not call getMessage() or super().format(), even for tracebacks.
        data = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": {20: "INFO", 30: "WARNING", 40: "ERROR"}.get(record.levelno, "OTHER"),
        }
        current = request_id.get()
        if type(current) is UUID:
            data["request_id"] = str(current)
        fields = vars(record)
        stage = fields.get("stage")
        if type(stage) is str and stage in STAGES:
            data["stage"] = stage
        if type(fields.get("error_code")) is Code:
            data["error_code"] = fields["error_code"].value
        for key, maximum in (("status", 599), ("duration_ms", 86400000), ("entity_count", 2000)):
            value = fields.get(key)
            if type(value) is int and 0 <= value <= maximum:
                data[key] = value
        return json.dumps(data)


class PrivateFileHandler(RotatingFileHandler):
    def handleError(self, record):
        # Standard logging diagnostics can print the original record and stack.
        pass


def emit(channel, stage, *, code=None, status=None, duration_ms=None, entity_count=None):
    """Logging is best effort and has no role in authorizing provider requests."""
    try:
        level = {"application": logging.INFO, "security": logging.WARNING,
                 "error": logging.ERROR}[channel]
        logging.getLogger(f"shield.{channel}").log(level, "", extra={
            "stage": stage, "error_code": code, "status": status,
            "duration_ms": duration_ms, "entity_count": entity_count,
        })
    except Exception:
        # Never fall back to printing a log record or an exception.
        pass


def logging_config(directory):
    handlers = {"discard": {"class": "logging.NullHandler"}}
    loggers = {}
    for channel, level in (("application", "INFO"), ("error", "ERROR"), ("security", "WARNING")):
        path = directory / f"{channel}.log"
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.touch()
        except OSError:
            # Delayed opening allows startup even on a read-only filesystem.
            pass
        handlers[channel] = {
            "class": "privacy_shield.events.PrivateFileHandler",
            "formatter": "metadata", "filename": str(path), "encoding": "utf-8",
            "maxBytes": 5 * 1024 * 1024, "backupCount": 5, "delay": True, "level": level,
        }
        loggers[f"shield.{channel}"] = {
            "handlers": [channel], "level": level, "propagate": False,
        }
    # Suppress Django request lines, admin error emails, SQL and SDK diagnostics.
    # New library loggers also terminate at a NullHandler instead of stderr.
    for name in ("django", "django.server", "google", "httpx", "httpcore", "presidio-analyzer"):
        loggers[name] = {"handlers": ["discard"], "propagate": False}
    return {
        "version": 1, "disable_existing_loggers": True,
        "formatters": {"metadata": {"()": "privacy_shield.events.MetadataFormatter"}},
        "handlers": handlers, "loggers": loggers,
        "root": {"handlers": ["discard"], "level": "WARNING"},
    }
