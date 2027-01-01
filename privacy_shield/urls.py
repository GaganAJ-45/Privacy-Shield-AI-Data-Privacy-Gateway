"""Backend, admin, API documentation and health routes."""
import sys

from django.contrib import admin
from django.urls import include, path, re_path
from privacy_shield.views import health_check, frontend

urlpatterns = [
    re_path(r"^(?:chat|dashboard|settings|login|register)?/?$", frontend, name="frontend"),
    path('api/', include('ai_gateway.api.urls')),
    path('admin/', admin.site.urls),
    path('', include('ai_gateway.urls')),
    path('health/', health_check, name='health-check'),
]

# Serve installed admin and API documentation assets during local development.
if "runserver" in sys.argv:
    from django.contrib.staticfiles.views import serve

    urlpatterns.append(path("static/<path:path>", serve, {"insecure": True}))
