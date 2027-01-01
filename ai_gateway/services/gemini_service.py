"""Send only locally validated text to the Gemini Developer API."""

import os
import re

from django.conf import settings
from dotenv import dotenv_values
from google import genai
from google.genai._interactions_errors import APITimeoutError

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_FALLBACK = "gemini-3.5-flash-lite"
PLACEHOLDER_INSTRUCTIONS = (
    "Answer concisely. Copy relevant privacy placeholders exactly as they appear "
    "in the message, including brackets, even when asked for an exact address. "
    "Write email placeholders as plain text. Do not put them in links or mailto URLs. "
    "Never invent placeholders, including for greetings or signatures, or infer hidden values."
)
_TOKEN = re.compile(r"\[[A-Za-z_]+_\d+\]")


class GeminiServiceError(RuntimeError):
    """Safe failure with no provider payload."""


    local_result: dict | None = None


class GeminiPlaceholderError(GeminiServiceError):
    """The model introduced a token absent from the sanitized input."""


class GeminiConfigurationError(GeminiServiceError):
    """Missing local credentials."""


class GeminiRateLimitError(GeminiServiceError):
    """Rate or quota limit reached."""


class GeminiAuthenticationError(GeminiServiceError):
    """Credentials rejected or access denied."""


class GeminiUnavailableError(GeminiServiceError):
    """Temporary service outage or timeout."""


def _request(client, model, text):
    try:
        return client.interactions.create(
            model=model,
            input=text,
            system_instruction=PLACEHOLDER_INSTRUCTIONS,
            generation_config={"max_output_tokens": 2048},
            timeout=15.0,
            store=False,
        )
    except Exception as exc:
        if isinstance(exc, (TimeoutError, APITimeoutError)) or getattr(
            exc, "status_code", None
        ) in (503, 504):
            raise GeminiUnavailableError("Temporary Gemini outage.") from None
        raise


def generate_response(sanitized_text: str) -> str:
    if not isinstance(sanitized_text, str) or not sanitized_text.strip():
        raise ValueError("Expected non-empty sanitized text.")

    config = dotenv_values(settings.BASE_DIR / ".env")
    key = (os.getenv("GEMINI_API_KEY", config.get("GEMINI_API_KEY")) or "").strip()
    if not key:
        raise GeminiConfigurationError("Gemini API key missing.")
    model = (os.getenv("GEMINI_MODEL", config.get("GEMINI_MODEL")) or "").strip() or DEFAULT_MODEL
    fallback = (os.getenv("GEMINI_FALLBACK_MODEL", config.get(
        "GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK if model == DEFAULT_MODEL else ""
    )) or "").strip()
    try:
        # Keep one attempt per model instead of retrying an overloaded model.
        with genai.Client(api_key=key, vertexai=False, http_options={
            "retry_options": {"attempts": 1}
        }) as client:
            try:
                response = _request(client, model, sanitized_text)
            except GeminiUnavailableError:
                if not fallback or fallback == model:
                    raise
                response = _request(client, fallback, sanitized_text)
            reply = response.output_text
            response_status = response.status
    except GeminiUnavailableError:
        raise
    except Exception as exc:
        # SDK errors can include request text. Only use status and reason locally.
        status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        if status == 429:
            raise GeminiRateLimitError("Gemini usage limit reached.") from None
        if status in (401, 403) or (status == 400 and "API_KEY_INVALID" in str(exc)):
            raise GeminiAuthenticationError("Gemini access denied.") from None
        raise GeminiServiceError("Gemini request failed.") from None

    if response_status != "completed" or not isinstance(reply, str) or not reply.strip():
        raise GeminiServiceError("Gemini returned no complete answer.")
    if set(_TOKEN.findall(reply)) - set(_TOKEN.findall(sanitized_text)):
        raise GeminiPlaceholderError("Gemini returned an unknown placeholder.")
    return reply
