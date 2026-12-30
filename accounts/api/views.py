"""Local JSON account registration and session management."""

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_gateway.api.serializers import ErrorResult
from ai_gateway.api.errors import api_error
from privacy_shield.events import Code, emit
from .serializers import (
    CsrfResult, CurrentUserResult, CurrentUserSerializer, LoginResult, LoginSerializer,
    LogoutResult, PublicUserSerializer, RegistrationResult, RegistrationSerializer,
)
from .throttles import LoginThrottle, RegistrationThrottle


EXAMPLE_ID = "915e66d8-6a8d-4829-aa30-dc27a7c6714e"
EXAMPLE_USER = {"first_name": "Vinay", "last_name": "Jayappa", "email": "vinay@example.com"}


class PublicSessionView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [SessionAuthentication]
    http_method_names = ["post", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # DRF's SessionAuthentication normally skips CSRF for anonymous clients.
        if request.method == "POST" and not request.user.is_authenticated:
            SessionAuthentication().enforce_csrf(request)


@method_decorator(sensitive_post_parameters(), name="dispatch")
class RegistrationView(PublicSessionView):
    throttle_classes = [RegistrationThrottle]

    @extend_schema(
        auth=[],
        description=(
            "Create an ordinary local account and profile without signing in. "
            "First GET /api/v1/auth/csrf/ and send the cookie and X-CSRFToken. "
            "Send only the listed JSON fields. Passwords must match exactly and satisfy Django "
            "password policy. Accept terms with boolean true. Five attempts per IP per minute."
        ),
        request=RegistrationSerializer,
        responses={
            201: RegistrationResult,
            400: OpenApiResponse(ErrorResult, description=(
                "INVALID_INPUT, REGISTRATION_FAILED, PASSWORD_MISMATCH, WEAK_PASSWORD, "
                "INVALID_PHONE_NUMBER or TERMS_NOT_ACCEPTED."
            )),
            403: OpenApiResponse(ErrorResult, description="Local access or session CSRF check failed."),
            405: ErrorResult, 406: ErrorResult, 415: ErrorResult,
            429: OpenApiResponse(ErrorResult, description="Rate limited. Wait Retry-After seconds."),
            500: OpenApiResponse(ErrorResult, description="INTERNAL_SERVER_ERROR"),
        },
        examples=[
            OpenApiExample("Synthetic account", request_only=True, value={
                **EXAMPLE_USER, "phone_number": "+1 202-555-0142",
                "password": "Sample-only-7!Qm", "confirm_password": "Sample-only-7!Qm",
                "terms_accepted": True,
            }),
            OpenApiExample("Created", response_only=True, status_codes=["201"], value={
                "success": True, "request_id": EXAMPLE_ID, "message": "Account created successfully.",
                "data": {"id": 1, **EXAMPLE_USER},
            }),
            OpenApiExample("Validation", response_only=True, status_codes=["400"], value={
                "success": False, "request_id": EXAMPLE_ID,
                "error": {"code": "PASSWORD_MISMATCH", "message": "The passwords do not match."},
            }),
            OpenApiExample("Throttled", response_only=True, status_codes=["429"], value={
                "success": False, "request_id": EXAMPLE_ID,
                "error": {"code": "RATE_LIMITED", "message": "Too many registration attempts. Please try again later."},
            }),
        ],
    )
    def post(self, request):
        registration = RegistrationSerializer(data=request.data)
        registration.is_valid(raise_exception=True)
        user = registration.save()
        return Response({
            "success": True,
            "message": "Account created successfully.",
            "request_id": str(request.request_id),
            "data": PublicUserSerializer(user).data,
        }, status=201)


class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        description="Keep the csrftoken cookie. Send csrf_token as X-CSRFToken on POST. Refresh after login.",
        responses={200: CsrfResult},
        examples=[OpenApiExample("CSRF", value={"success": True, "request_id": EXAMPLE_ID,
                                                 "csrf_token": "masked-example-token"})],
    )
    def get(self, request):
        return Response({"success": True, "request_id": str(request.request_id),
                         "csrf_token": get_token(request._request)})


@method_decorator(sensitive_post_parameters(), name="dispatch")
class LoginView(PublicSessionView):
    throttle_classes = [LoginThrottle]

    @extend_schema(
        auth=[], request=LoginSerializer,
        description="Send X-CSRFToken and csrftoken even when anonymous. Keep the new HttpOnly "
                    "sessionid and refreshed csrftoken cookies. Five attempts per IP per minute.",
        responses={200: LoginResult, 400: ErrorResult, 401: ErrorResult, 403: ErrorResult,
                   415: ErrorResult, 429: ErrorResult, 500: ErrorResult},
        examples=[
            OpenApiExample("Credentials", request_only=True,
                           value={"email": EXAMPLE_USER["email"], "password": "Sample-only-7!Qm"}),
            OpenApiExample("Signed in", response_only=True, value={
                "success": True, "message": "Login successful.", "request_id": EXAMPLE_ID,
                "data": {"id": 1, **EXAMPLE_USER},
            }),
            OpenApiExample("Invalid credentials", response_only=True, status_codes=["401"], value={
                "success": False, "request_id": EXAMPLE_ID,
                "error": {"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
            }),
        ],
    )
    @sensitive_variables()
    def post(self, request):
        form = LoginSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        http = request._request
        user = authenticate(http, username=form.validated_data["email"],
                            password=form.validated_data["password"])
        if user is None or not user.is_active:
            return api_error(request, 401, code=Code.INVALID_CREDENTIALS, stage="login",
                             message="Invalid email or password.")
        previous = http.session.session_key
        login(http, user)
        # Django keeps the key if the same authenticated user signs in again.
        if previous and http.session.session_key == previous:
            http.session.cycle_key()
        emit("application", "login", status=200)
        return Response({"success": True, "message": "Login successful.",
                         "request_id": str(request.request_id), "data": PublicUserSerializer(user).data})


class ProtectedSessionView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class LogoutView(ProtectedSessionView):
    @extend_schema(
        request=None, description="Send sessionid and current X-CSRFToken. Invalidate this session only.",
        responses={200: LogoutResult, 401: ErrorResult, 403: ErrorResult},
        examples=[OpenApiExample("Signed out", response_only=True, value={
            "success": True, "request_id": EXAMPLE_ID, "message": "Logout successful.",
        })],
    )
    def post(self, request):
        logout(request._request)
        emit("application", "logout", status=200)
        return Response({"success": True, "request_id": str(request.request_id),
                         "message": "Logout successful."})


class CurrentUserView(ProtectedSessionView):
    @extend_schema(
        description="Return the current session owner. Missing profiles have an empty phone number.",
        responses={200: CurrentUserResult, 401: ErrorResult, 403: ErrorResult},
        examples=[OpenApiExample("Current account", response_only=True, value={
            "success": True, "request_id": EXAMPLE_ID,
            "data": {"id": 1, **EXAMPLE_USER, "phone_number": "+12025550142",
                     "date_joined": "2026-12-30T10:00:00Z"},
        })],
    )
    def get(self, request):
        return Response({"success": True, "request_id": str(request.request_id),
                         "data": CurrentUserSerializer(request.user).data})
