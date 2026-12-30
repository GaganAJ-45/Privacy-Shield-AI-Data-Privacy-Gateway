"""HTTP registration tests run only against Django's isolated test database."""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from privacy_shield.events import MetadataFormatter
from .api.serializers import RegistrationSerializer
from .api.throttles import RegistrationThrottle
from .models import UserProfile

User = get_user_model()
URL = "/api/v1/auth/register/"
PASSWORD = "  Example-only-Q7!az  "
EMAIL = "sample@example.com"


def payload(**changes):
    return {
        "first_name": "Zoë", "last_name": "李", "email": EMAIL,
        "password": PASSWORD, "confirm_password": PASSWORD, "terms_accepted": True,
        **changes,
    }


class RegistrationSetup:
    def setUp(self):
        super().setUp()
        self.api = APIClient(enforce_csrf_checks=True)
        token = self.api.get("/api/v1/auth/csrf/").json()["csrf_token"]
        self.api.credentials(HTTP_X_CSRFTOKEN=token)
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id(),
        }}))
        self.enterContext(patch.object(RegistrationThrottle, "limit", 100))
        self.enterContext(patch("ai_gateway.services.gemini_service.genai.Client",
                                side_effect=AssertionError("Unexpected provider invocation")))

    def submit(self, **changes):
        return self.api.post(URL, payload(**changes), format="json")

    def check_error(self, response, code="INVALID_INPUT", status=400):
        self.assertEqual(response.status_code, status)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["X-Error-Code"], code)
        data = response.json()
        self.assertEqual(set(data), {"success", "request_id", "error"})
        self.assertIs(data["success"], False)
        self.assertEqual(data["request_id"], response["X-Request-ID"])
        self.assertEqual(data["error"]["code"], code)
        self.assertEqual(set(data["error"]), {"code", "message"})
        for marker in (EMAIL, PASSWORD.strip(), "Traceback", "IntegrityError", "1062"):
            self.assertFalse(marker in str(data))


class RegistrationTests(RegistrationSetup, TestCase):
    def test_anonymous_creation_and_public_fields(self):
        response = self.submit(email="  Sample@Example.COM ", phone_number="+1 202-555-0142")
        self.assertEqual(response.status_code, 201)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(UUID(response["X-Request-ID"]).version, 4)
        user = User.objects.get()
        self.assertEqual(response.json(), {
            "success": True, "request_id": response["X-Request-ID"],
            "message": "Account created successfully.",
            "data": {"id": user.pk, "first_name": "Zoë", "last_name": "李", "email": EMAIL},
        })
        self.assertEqual(user.username, EMAIL)
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(user.profile.phone_number, "+12025550142")
        self.assertIsNotNone(user.profile.terms_accepted_at)
        self.assertEqual(UserProfile.objects.count(), 1)

    def test_optional_phone_and_no_automatic_login(self):
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(UserProfile.objects.get().phone_number, "")
        self.assertNotIn("sessionid", self.api.cookies)
        self.assertEqual(self.api.post("/api/v1/process/", {}, format="json").status_code, 401)

    def test_password_preserved_and_hashed(self):
        self.assertEqual(self.submit().status_code, 201)
        user = User.objects.get()
        self.assertTrue(user.password != PASSWORD and user.check_password(PASSWORD))
        self.assertFalse(user.check_password(PASSWORD.strip()))
        fields = RegistrationSerializer().fields
        self.assertTrue(fields["password"].write_only and fields["confirm_password"].write_only)
        self.assertFalse(hasattr(user, "confirm_password") or hasattr(user.profile, "confirm_password"))

    def test_duplicate_identity(self):
        self.assertEqual(self.submit().status_code, 201)
        for email in (EMAIL, EMAIL.upper(), " Sample@Example.com "):
            self.check_error(self.submit(email=email), "REGISTRATION_FAILED")
        self.assertEqual((User.objects.count(), UserProfile.objects.count()), (1, 1))

    def test_invalid_and_oversize_email(self):
        address = "a" * 60 + "@" + "b" * 50 + "." + "c" * 34 + ".com"
        for address_value in ("invalid", "  ", "x" + address):
            self.check_error(self.submit(email=address_value))
        self.assertEqual(self.submit(email=" " + address + " ").status_code, 201)

    def test_required_fields(self):
        for name in payload():
            with self.subTest(field=name):
                data = payload()
                del data[name]
                self.check_error(self.api.post(URL, data, format="json"),
                                 "TERMS_NOT_ACCEPTED" if name == "terms_accepted" else "INVALID_INPUT")

    def test_empty_and_oversize_names(self):
        for name in ("first_name", "last_name"):
            for value in ("", "  \t", "a" * 151):
                self.check_error(self.submit(**{name: value}))

    def test_strict_field_types(self):
        for field in ("first_name", "last_name", "password", "confirm_password", "phone_number", "email"):
            for value in (123, False, {}, [], None):
                self.check_error(self.submit(**{field: value}))
        self.assertFalse(User.objects.exists())

    def test_terms_require_json_true(self):
        for value in (False, "true", 1, 1.0, None, [], {}):
            self.check_error(self.submit(terms_accepted=value), "TERMS_NOT_ACCEPTED")
        self.assertFalse(User.objects.exists())

    def test_password_mismatch(self):
        self.check_error(self.submit(confirm_password=PASSWORD.strip()), "PASSWORD_MISMATCH")

    def test_password_policy(self):
        for password in ("short", "123456789123", "password", EMAIL):
            self.check_error(self.submit(password=password, confirm_password=password), "WEAK_PASSWORD")
        self.assertFalse(User.objects.exists())

    def test_phone_validation(self):
        for phone in ("no number", "+12", "12345", "+1 202-555-0142ext3", "1" * 21):
            self.check_error(self.submit(phone_number=phone), "INVALID_PHONE_NUMBER")
        self.assertEqual(self.submit(phone_number="9876543210").status_code, 201)
        self.assertEqual(UserProfile.objects.get().phone_number, "+919876543210")

    def test_unexpected_fields_and_privileges(self):
        for field in ("username", "is_staff", "is_superuser", "is_active", "groups",
                      "user_permissions", "terms_accepted_at", "extra"):
            self.check_error(self.submit(**{field: True}))
        self.assertFalse(User.objects.exists())

    def test_rate_limit(self):
        with patch.object(RegistrationThrottle, "limit", 5), patch("accounts.api.throttles.time", return_value=61):
            for _ in range(5):
                self.check_error(self.submit(first_name=""))
            response = self.submit()
            self.check_error(response, "RATE_LIMITED", 429)
            self.assertEqual(response["Retry-After"], "59")
            self.assertEqual(self.api.get("/api/v1/health/").status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_unsupported_methods_and_invalid_json(self):
        for method in ("get", "patch", "put", "delete"):
            self.check_error(getattr(self.api, method)(URL), status=405)
        self.check_error(self.api.post(URL, b"{", content_type="application/json"))
        self.check_error(self.api.post(URL, "invalid", content_type="text/plain"), status=415)

    def test_session_csrf_and_local_access(self):
        self.check_error(self.api.post(URL, payload(), format="json", REMOTE_ADDR="192.0.2.1"),
                         "ACCESS_DENIED", 403)
        self.api.force_login(User.objects.create_user(username="fixture"))
        self.api.credentials()
        self.check_error(self.submit(), "CSRF_FAILED", 403)
        self.assertFalse(UserProfile.objects.exists())

    def test_registration_logs_and_internal_errors(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(MetadataFormatter())
        for name in ("shield.application", "shield.error", "shield.security"):
            logger = logging.getLogger(name)
            logger.addHandler(handler)
            self.addCleanup(logger.removeHandler, handler)
        with patch.object(UserProfile.objects, "create", side_effect=RuntimeError(EMAIL + PASSWORD)):
            self.check_error(self.submit(), "INTERNAL_SERVER_ERROR", 500)
        self.assertFalse(User.objects.exists())
        self.assertEqual(self.submit(phone_number="+1 202-555-0142").status_code, 201)
        self.check_error(self.submit(), "REGISTRATION_FAILED")
        logs = stream.getvalue()
        self.assertIn("REGISTRATION_FAILED", logs)
        self.assertIn("INTERNAL_SERVER_ERROR", logs)
        for marker in (PASSWORD.strip(), EMAIL, "Zoë", "李", "202-555", "12025550142",
                       "confirm_password", User.objects.get().password):
            self.assertFalse(marker in logs)

    def test_documented_contract(self):
        response = self.api.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
        schema = json.loads(response.content)
        operation = schema["paths"][URL]["post"]
        self.assertFalse(operation.get("security"))
        self.assertTrue({"201", "400", "429"} <= operation["responses"].keys())
        contract = schema["components"]["schemas"]["Registration"]
        self.assertEqual(set(contract["required"]), set(payload()))
        self.assertTrue(contract["properties"]["password"]["writeOnly"])


class ConcurrentRegistrationTests(RegistrationSetup, TransactionTestCase):
    def test_simultaneous_case_variants(self):
        barrier = Barrier(2, timeout=30)

        def synchronize(execute, sql, params, many, context):
            if sql.startswith("INSERT INTO " + connection.ops.quote_name(User._meta.db_table)):
                barrier.wait()
            return execute(sql, params, many, context)

        def submit(email):
            try:
                with connection.execute_wrapper(synchronize):
                    return APIClient().post(URL, payload(email=email), format="json")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, (EMAIL, EMAIL.upper())))
        self.assertCountEqual([r.status_code for r in results], [201, 400])
        self.check_error(next(r for r in results if r.status_code == 400), "REGISTRATION_FAILED")
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(UserProfile.objects.get().user_id, User.objects.get().pk)
