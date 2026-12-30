"""Create an email identity and its profile as one database transaction."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from accounts.models import UserProfile


class DuplicateEmailError(ValidationError):
    """The canonical identity is already taken."""


def normalize_email_identity(email):
    """Use the same canonical value for future email login and user creation."""
    if not isinstance(email, str):
        raise ValidationError("Enter a valid email address.", code="invalid_email")
    user_model = get_user_model()
    identity = user_model.normalize_username(email.strip()).casefold()
    try:
        # Both fields must accept the address, including username's shorter limit.
        for field in ("email", "username"):
            user_model._meta.get_field(field).clean(identity, None)
    except ValidationError:
        raise ValidationError("Enter a supported email address of at most 150 characters.",
                              code="invalid_email") from None
    return identity


@sensitive_variables()
def create_user_with_profile(*, email, password, first_name="", last_name="",
                             phone_number="", terms_accepted=False):
    """Return a saved User with a profile. Only a literal True records consent."""
    identity = normalize_email_identity(email)
    if not isinstance(password, str) or not password.strip():
        raise ValidationError("A password is required.", code="invalid_password")
    if type(terms_accepted) is not bool:
        raise ValidationError("Consent must be a boolean.", code="invalid_consent")
    if phone_number is None:
        phone_number = ""
    user_model = get_user_model()
    user = user_model(username=identity, email=identity)
    for field, value in (("first_name", first_name), ("last_name", last_name)):
        if not isinstance(value, str):
            raise ValidationError("Names must be text.", code="invalid_name")
        setattr(user, field, user_model._meta.get_field(field).clean(value.strip(), user))
    if not isinstance(phone_number, str):
        raise ValidationError("Phone number must be text.", code="invalid_phone")
    phone = UserProfile._meta.get_field("phone_number").clean(phone_number.strip(), None)
    validate_password(password, user)
    # A pre-existing admin account may use a non-email username. This courtesy
    # check does not replace the unique username constraint for concurrent inserts.
    if user_model.objects.filter(email__iexact=identity).exists():
        raise DuplicateEmailError("Email identity unavailable.", code="duplicate_email")
    user.set_password(password)

    with transaction.atomic():
        try:
            # The unique index decides races. No check-then-insert window.
            user.save(force_insert=True)
        except IntegrityError as exc:
            # MySQL duplicate key on this insert can only be the unique username.
            if exc.args and exc.args[0] == 1062:
                raise DuplicateEmailError("Email identity unavailable.", code="duplicate_email") from None
            raise
        UserProfile.objects.create(
            user=user,
            phone_number=phone,
            terms_accepted_at=timezone.now() if terms_accepted else None,
        )
    return user
