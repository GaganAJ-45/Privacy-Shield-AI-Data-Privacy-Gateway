"""HTTP pipeline tests with a disconnected Gemini client."""

import os
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.middleware import get_user
from django.test import SimpleTestCase

from ai_gateway.services.gemini_service import PLACEHOLDER_INSTRUCTIONS


def answer(text):
    return SimpleNamespace(status="completed", output_text=text)


def echo(**request):
    return answer(request["input"])


class FormUserMixin:
    """Give database-free pipeline tests an authenticated form principal only."""
    def setUp(self):
        super().setUp()

        def principal(request):
            if request.path == "/process/":
                return SimpleNamespace(is_authenticated=True, is_active=True)
            return get_user(request)

        self.enterContext(patch("django.contrib.auth.middleware.get_user", new=principal))


class PipelineCase(FormUserMixin, SimpleTestCase):
    # SimpleTestCase forbids database queries, including writes.
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, {
            "GEMINI_API_KEY": "offline-test-credential",
            "GEMINI_MODEL": "primary",
            "GEMINI_FALLBACK_MODEL": "fallback",
        }))
        self.sdk = self.enterContext(patch("ai_gateway.services.gemini_service.genai.Client"))
        self.create = self.sdk.return_value.__enter__.return_value.interactions.create
        self.create.side_effect = echo

    def post(self, text):
        return self.client.post("/process/", {"message": text})

    def check_request(self, expected, model="primary", index=-1):
        call = self.create.call_args_list[index]
        # Exact allowlist also excludes nested mappings and detection records.
        self.assertFalse(call.args)
        self.assertTrue(call.kwargs == {
            "model": model, "input": expected, "store": False,
            "timeout": 15.0, "generation_config": {"max_output_tokens": 2048},
            "system_instruction": PLACEHOLDER_INSTRUCTIONS,
        }, "Unexpected Gemini request")

    def check_success(self, response, sanitized, counts, restored, reply=None, model="primary"):
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(response.json() == {
            "redacted_message": sanitized,
            "detected_categories": [
                {"entity_type": kind, "count": count} for kind, count in sorted(counts.items())
            ],
            "total_detected_entities": sum(counts.values()),
            "ai_response": (reply if reply is not None else sanitized).strip(),
            "restored_response": restored,
            "restoration_success": True,
        }, "Unexpected response fields or values")
        self.check_request(sanitized, model)
