"""Shared pipeline failures. Never render exception arguments to users."""


class MessageValidationError(ValueError):
    """A required message was missing or invalid."""


class MessageTooLong(MessageValidationError):
    """Input exceeded the configured message limit."""


class DetectionOrRedactionError(RuntimeError):
    """Base for fail-closed local errors, including privacy validation."""


class DetectionError(DetectionOrRedactionError):
    """The local detector could not analyze the message."""


class EntityMatchingError(DetectionOrRedactionError):
    """Local identity matching failed."""


class RedactionError(DetectionOrRedactionError):
    """Sensitive spans could not be redacted."""


class InternalServerError(RuntimeError):
    """Unexpected failure with no public diagnostics."""
