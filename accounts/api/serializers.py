"""Accept only explicit registration inputs and expose a small public result."""

import re

import phonenumbers
from django.core.exceptions import ValidationError as DjangoValidationError
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers

from accounts.services.user_service import (
    DuplicateEmailError, create_user_with_profile, normalize_email_identity,
)
from privacy_shield.events import Code


class RegistrationSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.CharField(help_text="Valid email, up to 150 characters after normalization.")
    phone_number = serializers.CharField(
        required=False, allow_blank=True, help_text="International number with +, or Indian national number."
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False, style={"input_type": "password"})
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False, style={"input_type": "password"})
    terms_accepted = serializers.BooleanField(write_only=True, help_text="Must be JSON true.")

    @sensitive_variables()
    def to_internal_value(self, data):
        # Reject extras and implicit DRF string/boolean conversions before parsing.
        if not isinstance(data, dict) or data.keys() - self.fields.keys():
            raise serializers.ValidationError({"non_field_errors": ["Invalid fields."]})
        if data.get("terms_accepted") is not True:
            raise serializers.ValidationError({"terms_accepted": ["Consent required."]},
                                              code=Code.TERMS_NOT_ACCEPTED)
        if any(not isinstance(v, str) for k, v in data.items() if k != "terms_accepted"):
            raise serializers.ValidationError({"non_field_errors": ["Expected strings."]})
        return super().to_internal_value(data)

    def validate_phone_number(self, value):
        if not value:
            return ""
        if len(value) <= 20 and re.fullmatch(r"\+?[\d ().-]+", value):
            try:
                number = phonenumbers.parse(value, "IN")
                if phonenumbers.is_valid_number(number):
                    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
            except phonenumbers.NumberParseException:
                pass
        raise serializers.ValidationError("Invalid phone number.", code=Code.INVALID_PHONE_NUMBER)

    @sensitive_variables()
    def validate(self, attrs):
        if attrs.pop("confirm_password") != attrs["password"]:
            raise serializers.ValidationError("Passwords differ.", code=Code.PASSWORD_MISMATCH)
        return attrs

    @sensitive_variables()
    def create(self, validated_data):
        try:
            return create_user_with_profile(**validated_data)
        except DuplicateEmailError:
            raise serializers.ValidationError("Registration failed.", code=Code.REGISTRATION_FAILED) from None
        except DjangoValidationError as exc:
            # Django's configured password validators report password_* codes.
            weak = any((item.code or "").startswith("password_") or item.code == "invalid_password"
                       for item in exc.error_list)
            code = Code.WEAK_PASSWORD if weak else Code.INVALID_INPUT
            raise serializers.ValidationError("Invalid registration.", code=code) from None


class PublicUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    email = serializers.EmailField()


class RegistrationResult(serializers.Serializer):
    success = serializers.BooleanField()
    message = serializers.CharField()
    request_id = serializers.UUIDField()
    data = PublicUserSerializer()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False,
                                     style={"input_type": "password"})

    @sensitive_variables()
    def to_internal_value(self, data):
        if (not isinstance(data, dict) or set(data) != {"email", "password"}
                or not all(isinstance(value, str) and value.strip() for value in data.values())):
            raise serializers.ValidationError({"non_field_errors": ["Invalid login fields."]})
        return super().to_internal_value(data)

    def validate_email(self, value):
        return normalize_email_identity(value)


class SessionResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()


class LogoutResult(SessionResult):
    message = serializers.CharField()


class LoginResult(LogoutResult):
    data = PublicUserSerializer()


class CurrentUserSerializer(PublicUserSerializer):
    phone_number = serializers.SerializerMethodField()
    date_joined = serializers.DateTimeField()

    def get_phone_number(self, user) -> str:
        profile = getattr(user, "profile", None)
        return profile.phone_number if profile else ""


class CurrentUserResult(SessionResult):
    data = CurrentUserSerializer()


class CsrfResult(SessionResult):
    csrf_token = serializers.CharField()
