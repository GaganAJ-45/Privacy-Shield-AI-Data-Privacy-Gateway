"""Real Django authentication over HTTP with CSRF checks and an offline provider."""

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from privacy_shield.events import MetadataFormatter
from tests import answer
from .services.user_service import create_user_with_profile

BASE = "/api/v1/auth/"
LOGIN, LOGOUT, ME, CSRF, REGISTER = [BASE + name + "/" for name in (
    "login", "logout", "me", "csrf", "register"
)]
PROCESS = "/api/v1/process/"
EMAIL = "session@example.com"
PASSWORD = "  Synthetic!Qet590  "
CREDENTIALS = {"email": EMAIL, "password": PASSWORD}
COOKIE = settings.SESSION_COOKIE_NAME


def token(client):
    return client.get(CSRF).json()["csrf_token"]


def post(client, url, data=None):
    return client.post(url, data or {}, format="json", HTTP_X_CSRFTOKEN=token(client))


class SessionSetup:
    def setUp(self):
        super().setUp()
        self.api = APIClient(enforce_csrf_checks=True)
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id(),
        }}))
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY="offline-test-credential"))
        self.sdk = self.enterContext(patch("ai_gateway.services.gemini_service.genai.Client"))
        self.create = self.sdk.return_value.__enter__.return_value.interactions.create
        self.create.return_value = answer("Reply to [EMAIL_1].")

    def check(self, response, status=200, code=None):
        self.assertEqual(response.status_code, status)
        self.assertIn("no-store", response["Cache-Control"])
        body = response.json()
        self.assertEqual(body["request_id"], response["X-Request-ID"])
        self.assertEqual(UUID(body["request_id"]).version, 4)
        self.assertIs(body["success"], code is None)
        if code:
            self.assertEqual(response["X-Error-Code"], code)
            self.assertEqual(body["error"]["code"], code)
            self.assertEqual(set(body), {"success", "request_id", "error"})
        return body


class SessionTests(SessionSetup, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_user_with_profile(**CREDENTIALS, first_name="Demo", last_name="Example",
                                            phone_number="+12025550142")

    def login(self):
        response = post(self.api, LOGIN, CREDENTIALS)
        self.check(response)
        return response

    def test_login_normalized_identity_and_exact_password(self):
        result = self.check(post(self.api, LOGIN, {**CREDENTIALS, "email": " Session@EXAMPLE.COM "}))
        self.assertEqual(result["message"], "Login successful.")
        self.assertEqual(result["data"], {"id": self.user.pk, "email": EMAIL,
                                          "first_name": "Demo", "last_name": "Example"})
        self.assertTrue(Session.objects.filter(session_key=self.api.cookies[COOKIE].value).exists())

    def test_bad_password_unknown_and_inactive_are_indistinguishable(self):
        errors = []
        for fields in ({**CREDENTIALS, "password": PASSWORD.strip()},
                       {**CREDENTIALS, "email": "missing@example.com"}):
            errors.append(self.check(post(self.api, LOGIN, fields), 401, "INVALID_CREDENTIALS")["error"])
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        errors.append(self.check(post(self.api, LOGIN, CREDENTIALS), 401, "INVALID_CREDENTIALS")["error"])
        self.assertTrue(all(e == errors[0] for e in errors))
        self.assertEqual(errors[0]["message"], "Invalid email or password.")
        self.assertNotIn(COOKIE, self.api.cookies)

    def test_invalid_fields_never_authenticate(self):
        with patch("accounts.api.views.authenticate") as auth, patch(
            "accounts.api.throttles.LoginThrottle.limit", 20
        ):
            for data in ({}, {"email": EMAIL}, {"password": PASSWORD},
                         {**CREDENTIALS, "email": "invalid"}, {**CREDENTIALS, "password": " "},
                         {**CREDENTIALS, "password": False}, {**CREDENTIALS, "email": 5},
                         {**CREDENTIALS, "extra": True}):
                self.check(post(self.api, LOGIN, data), 400, "INVALID_INPUT")
            auth.assert_not_called()

    def test_rate_limit_and_reset(self):
        with patch("accounts.api.throttles.time", return_value=62):
            for _ in range(5):
                self.check(post(self.api, LOGIN, {}), 400, "INVALID_INPUT")
            response = post(self.api, LOGIN, CREDENTIALS)
            self.check(response, 429, "RATE_LIMIT_EXCEEDED")
            self.assertEqual(response["Retry-After"], "58")
            self.check(post(self.api, REGISTER, {}), 400, "TERMS_NOT_ACCEPTED")
        with patch("accounts.api.throttles.time", return_value=120):
            self.login()

    def test_anonymous_csrf(self):
        self.assertIn("csrf_token", self.check(self.api.get(CSRF)))
        with patch("accounts.api.views.authenticate") as auth:
            for path in (LOGIN, REGISTER):
                for headers in ({}, {"HTTP_X_CSRFTOKEN": "x" * 32}):
                    self.check(self.api.post(path, CREDENTIALS, format="json", **headers), 403, "CSRF_FAILED")
            auth.assert_not_called()

    def test_authenticated_csrf_and_rotation(self):
        old = token(self.api)
        self.login()
        for path in (LOGOUT, PROCESS):
            for headers in ({}, {"HTTP_X_CSRFTOKEN": old}):
                self.check(self.api.post(path, {}, format="json", **headers), 403, "CSRF_FAILED")
        self.check(self.api.get(ME))
        self.sdk.assert_not_called()

    def test_session_rotation_including_repeat_login(self):
        initial = self.api.session.session_key
        self.login()
        current = self.api.cookies[COOKIE].value
        self.assertTrue(initial != current)
        self.login()
        self.assertTrue(current != self.api.cookies[COOKIE].value)
        self.assertFalse(Session.objects.filter(session_key__in=[initial, current]).exists())

    def test_cookie_security(self):
        response = self.login()
        cookie = response.cookies[COOKIE]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(int(cookie["max-age"]), settings.SESSION_COOKIE_AGE)
        self.assertEqual(bool(cookie["secure"]), settings.SESSION_COOKIE_SECURE)

    @override_settings(SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True, SESSION_COOKIE_AGE=600)
    def test_secure_cookie_flags(self):
        response = self.login()
        self.assertTrue(response.cookies[COOKIE]["secure"])
        self.assertTrue(response.cookies[settings.CSRF_COOKIE_NAME]["secure"])
        self.assertEqual(int(response.cookies[COOKIE]["max-age"]), 600)

    def test_current_user_and_no_profile(self):
        self.login()
        data = self.check(self.api.get(ME))["data"]
        self.assertEqual(set(data), {"id", "email", "first_name", "last_name", "phone_number", "date_joined"})
        self.assertEqual(data["phone_number"], "+12025550142")
        self.user.profile.delete()
        self.assertEqual(self.check(self.api.get(ME))["data"]["phone_number"], "")

    def test_logged_out_endpoints(self):
        self.check(self.api.get(ME), 401, "AUTHENTICATION_REQUIRED")
        self.check(post(self.api, LOGOUT), 401, "AUTHENTICATION_REQUIRED")
        self.check(post(self.api, PROCESS), 401, "AUTHENTICATION_REQUIRED")
        self.sdk.assert_not_called()

    def test_expired_session(self):
        self.login()
        Session.objects.filter(session_key=self.api.cookies[COOKIE].value).update(
            expire_date=timezone.now() - timedelta(seconds=1))
        self.check(self.api.get(ME), 401, "SESSION_EXPIRED")

    def test_logout_and_replay(self):
        self.login()
        previous = self.api.cookies[COOKIE].value
        response = post(self.api, LOGOUT)
        self.assertEqual(self.check(response)["message"], "Logout successful.")
        self.assertEqual(response.cookies[COOKIE]["max-age"], 0)
        self.assertFalse(Session.objects.filter(session_key=previous).exists())
        replay = APIClient(enforce_csrf_checks=True)
        replay.cookies[COOKIE] = previous
        self.check(replay.get(ME), 401, "SESSION_EXPIRED")
        self.check(post(replay, PROCESS), 401, "AUTHENTICATION_REQUIRED")
        self.sdk.assert_not_called()

    def test_form_requires_authenticated_session(self):
        def submit():
            return self.api.post("/process/", {"message": EMAIL}, format="multipart",
                                 HTTP_X_CSRFTOKEN=token(self.api))
        denied = submit()
        self.assertEqual(denied.status_code, 401)
        self.assertNotIn("Location", denied)
        self.assertIn("no-store", denied["Cache-Control"])
        self.sdk.assert_not_called()
        self.login()
        self.assertTrue(submit().json()["restored_response"] == f"Reply to {EMAIL}.")
        self.assertTrue(self.create.call_args.kwargs["input"] == "[EMAIL_1]")
        self.check(post(self.api, LOGOUT))
        self.assertEqual(submit().status_code, 401)
        self.assertEqual(self.create.call_count, 1)

    def test_public_pages_and_local_docs(self):
        for path in ("/", "/health/", "/api/v1/health/", CSRF, "/api/docs/", "/api/redoc/"):
            self.assertEqual(self.api.get(path).status_code, 200)
        self.assertEqual(self.api.get("/api/docs/", REMOTE_ADDR="192.0.2.1").status_code, 403)
        self.sdk.assert_not_called()

    def test_session_only_me_and_logout(self):
        for url in (ME, LOGOUT):
            method = self.api.get if url == ME else self.api.post
            self.check(method(url, HTTP_AUTHORIZATION="Basic ignored"), 401, "AUTHENTICATION_REQUIRED")

    def test_privacy_and_logging(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(MetadataFormatter())
        for channel in ("application", "error", "security"):
            logger = logging.getLogger("shield." + channel)
            logger.addHandler(handler)
            self.addCleanup(logger.removeHandler, handler)
        csrf = token(self.api)
        failure = self.api.post(LOGIN, {**CREDENTIALS, "password": "sensitive-failure"},
                                format="json", HTTP_X_CSRFTOKEN=csrf)
        response = self.login()
        key = self.api.cookies[COOKIE].value
        current = self.api.get(ME)
        logout = post(self.api, LOGOUT)
        logs = stream.getvalue()
        self.assertIn("INVALID_CREDENTIALS", logs)
        self.assertIn('"stage": "login"', logs)
        self.assertIn('"stage": "logout"', logs)
        for marker in (EMAIL, "Demo", "+12025550142", "sensitive-failure", PASSWORD.strip(),
                       self.user.password, key, csrf):
            self.assertFalse(marker in logs)
        for result in (failure, response, current, logout):
            for marker in (PASSWORD.strip(), self.user.password, key, "sessionid", "sensitive-failure"):
                self.assertFalse(marker in result.content.decode())

    def test_internal_error_is_safe(self):
        with patch("accounts.api.views.authenticate", side_effect=RuntimeError(PASSWORD)):
            response = post(self.api, LOGIN, CREDENTIALS)
        self.check(response, 500, "INTERNAL_SERVER_ERROR")
        self.assertFalse(PASSWORD.strip() in response.content.decode())

    def test_register_to_logout(self):
        fields = {**CREDENTIALS, "email": "new@example.com", "confirm_password": PASSWORD,
                  "first_name": "New", "last_name": "Example", "terms_accepted": True}
        account = self.check(post(self.api, REGISTER, fields), 201)["data"]
        self.assertNotIn(COOKIE, self.api.cookies)
        self.check(post(self.api, LOGIN, {"email": fields["email"], "password": PASSWORD}))
        self.assertEqual(self.check(self.api.get(ME))["data"]["id"], account["id"])
        data = self.check(post(self.api, PROCESS, {"message": fields["email"]}))["data"]
        self.assertTrue(data["response"] == "Reply to new@example.com.")
        self.assertTrue(self.create.call_args.kwargs["input"] == "[EMAIL_1]")
        self.check(post(self.api, LOGOUT))
        self.check(self.api.get(ME), 401, "AUTHENTICATION_REQUIRED")
        self.check(post(self.api, PROCESS), 401, "AUTHENTICATION_REQUIRED")
        self.assertEqual(self.create.call_count, 1)

    def test_schema(self):
        schema = json.loads(self.api.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json").content)
        for path, method in ((CSRF, "get"), (ME, "get"), (LOGOUT, "post"), (LOGIN, "post"),
                             (REGISTER, "post"), (PROCESS, "post")):
            operation = schema["paths"][path][method]
            self.assertTrue(operation["responses"])
            if path in (ME, LOGOUT, PROCESS):
                self.assertIn({"cookieAuth": []}, operation["security"])


class ParallelSessionTests(SessionSetup, TransactionTestCase):
    def test_independent_accounts(self):
        emails = (EMAIL, "second@example.com")
        for address in emails:
            create_user_with_profile(email=address, password=PASSWORD)
        ready = Barrier(2, timeout=30)

        def run(address):
            try:
                client = APIClient(enforce_csrf_checks=True)
                result = post(client, LOGIN, {"email": address, "password": PASSWORD})
                ready.wait()
                return result.status_code, client.get(ME).json()["data"]["email"], client.cookies[COOKIE].value
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, emails))
        self.assertEqual([row[0] for row in results], [200, 200])
        self.assertTrue(tuple(row[1] for row in results) == emails)
        self.assertTrue(results[0][2] != results[1][2])
