from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from accounts.api.views import CsrfView, CurrentUserView, LoginView, LogoutView, RegistrationView

from .views import HealthView, ProcessView
from reports.api import AnalyticsSummary

app_name = "api"
urlpatterns = [
    path("v1/analytics/summary/", AnalyticsSummary.as_view(), name="analytics-summary"),
    path("v1/conversations/", include("conversations.urls")),
    path("v1/auth/register/", RegistrationView.as_view(), name="register"),
    path("v1/auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("v1/auth/login/", LoginView.as_view(), name="login"),
    path("v1/auth/logout/", LogoutView.as_view(), name="logout"),
    path("v1/auth/me/", CurrentUserView.as_view(), name="me"),
    path("v1/process/", ProcessView.as_view(), name="process"),
    path("v1/health/", HealthView.as_view(), name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api:schema"), name="docs"),
    path("redoc/", SpectacularRedocView.as_view(
        url_name="api:schema", template_name="api/redoc.html"
    ), name="redoc"),
]
