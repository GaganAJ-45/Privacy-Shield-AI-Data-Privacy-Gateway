"""
URL configuration for privacy_shield project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import sys

from django.contrib import admin
from django.urls import include, path
from privacy_shield.views import dashboard, health_check

urlpatterns = [
    path('api/', include('ai_gateway.api.urls')),
    path('admin/', admin.site.urls),
    path('', dashboard, name='dashboard'),
    path('', include('ai_gateway.urls')),
    path('health/', health_check, name='health-check'),
]

# Keep the local dashboard usable without enabling Django technical error pages.
if "runserver" in sys.argv:
    from django.contrib.staticfiles.views import serve

    urlpatterns.append(path("static/<path:path>", serve, {"insecure": True}))
