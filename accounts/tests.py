"""Exercise real constraints and transactions in Django's isolated test database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from .models import UserProfile
from .services.user_service import (
    DuplicateEmailError, create_user_with_profile, normalize_email_identity,
)

User = get_user_model()
EMAIL = "demo@example.com"
PASSWORD = "Synthetic-test-only!984"


def create(email=EMAIL, **kwargs):
    return create_user_with_profile(email=email, password=PASSWORD, **kwargs)


class ProfileTests(TestCase):
    def test_builtin_user_and_profile(self):
        user = create(first_name="Demo", last_name="Example", phone_number="+1 202-555-0142")
        user.refresh_from_db()
        self.assertEqual(User._meta.label, "auth.User")
        self.assertEqual((user.first_name, user.last_name), ("Demo", "Example"))
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.date_joined)
        self.assertEqual(user.profile.phone_number, "+1 202-555-0142")
        self.assertEqual(user.profile.user, user)
        self.assertIsNotNone(user.profile.created_at)
        self.assertIsNotNone(user.profile.updated_at)
        self.assertEqual(str(user.profile), f"User profile #{user.profile.pk}")

    def test_password_hash_and_builtin_authentication(self):
        user = create()
        self.assertTrue(user.password != PASSWORD and user.check_password(PASSWORD))
        self.assertEqual(authenticate(username=EMAIL, password=PASSWORD), user)
        self.assertIsNone(authenticate(username=EMAIL, password="wrong"))

    def test_optional_phone_and_default_consent(self):
        for user in (create(), create("another@example.com", phone_number=None, terms_accepted=False)):
            self.assertEqual(user.profile.phone_number, "")
            self.assertIsNone(user.profile.terms_accepted_at)

    def test_explicit_consent_only(self):
        start = timezone.now()
        profile = create(terms_accepted=True).profile
        self.assertTrue(start <= profile.terms_accepted_at <= timezone.now())
        self.assertTrue(timezone.is_aware(profile.terms_accepted_at))
        for flag in ("false", "true", 1, None):
            with self.assertRaises(ValidationError):
                create("other@example.com", terms_accepted=flag)
        self.assertEqual(User.objects.count(), 1)

    def test_single_profile_constraint(self):
        user = create()
        with self.assertRaises(IntegrityError), transaction.atomic():
            UserProfile.objects.create(user=user)
        self.assertEqual(UserProfile.objects.count(), 1)

    def test_case_insensitive_identity(self):
        user = create("  DeMo@EXAMPLE.COM  ")
        self.assertEqual(user.email, EMAIL)
        self.assertEqual(user.username, EMAIL)
        for spelling in (EMAIL, EMAIL.upper(), "  Demo@example.com "):
            with self.assertRaises(DuplicateEmailError) as error:
                create(spelling)
            self.assertNotIn(EMAIL, str(error.exception))
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(UserProfile.objects.count(), 1)

    def test_email_length_and_validation(self):
        address = "a" * 60 + "@" + "b" * 50 + "." + "c" * 34 + ".com"
        self.assertEqual(len(address), 150)
        self.assertEqual(create(address).username, address)
        for invalid in ("a" + address, "invalid", "", None, 123, "a!b@example.com"):
            with self.assertRaises(ValidationError):
                normalize_email_identity(invalid)

    def test_invalid_profile_and_password(self):
        for invalid in ("1" * 21, 555):
            with self.assertRaises(ValidationError):
                create(phone_number=invalid)
        for invalid in ("", None, "123"):
            with self.assertRaises(ValidationError):
                create_user_with_profile(email=EMAIL, password=invalid)
        self.assertFalse(User.objects.exists())

    def test_user_delete_cascades(self):
        user = create()
        user.delete()
        self.assertFalse(UserProfile.objects.exists())

    def test_profile_failure_rolls_back_user(self):
        def fail(**kwargs):
            self.assertTrue(User.objects.filter(pk=kwargs["user"].pk).exists())
            raise RuntimeError("Synthetic profile failure")

        with patch.object(UserProfile.objects, "create", side_effect=fail):
            with self.assertRaises(RuntimeError):
                create()
        self.assertFalse(User.objects.exists())
        self.assertFalse(UserProfile.objects.exists())

    def test_existing_admin_accounts_remain_compatible(self):
        user = User.objects.create_superuser(username="fixture", email=EMAIL, password=PASSWORD)
        self.assertTrue(admin.site.is_registered(User))
        self.assertTrue(admin.site.is_registered(UserProfile))
        self.assertFalse(UserProfile.objects.exists())
        profile = UserProfile.objects.create(user=user)
        self.assertEqual(user.profile, profile)
        self.assertEqual(authenticate(username="fixture", password=PASSWORD), user)

    def test_preexisting_admin_email_is_reserved(self):
        User.objects.create_user(username="operator", email=EMAIL.upper())
        with self.assertRaises(DuplicateEmailError):
            create()
        self.assertFalse(UserProfile.objects.exists())


class ConcurrentCreationTests(TransactionTestCase):
    def test_two_connections_cannot_claim_same_identity(self):
        # Synchronize at the actual INSERT, after both password hashes are ready.
        ready = Barrier(2, timeout=20)

        def simultaneous_insert(execute, sql, params, many, context):
            if sql.startswith("INSERT INTO " + connection.ops.quote_name(User._meta.db_table)):
                ready.wait()
            return execute(sql, params, many, context)

        def attempt(email):
            try:
                with connection.execute_wrapper(simultaneous_insert):
                    create(email)
                return "created"
            except DuplicateEmailError:
                return "duplicate"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, (EMAIL, EMAIL.upper())))
        self.assertCountEqual(outcomes, ["created", "duplicate"])
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(UserProfile.objects.get().user_id, User.objects.get().pk)
