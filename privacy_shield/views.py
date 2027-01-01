from django.http import JsonResponse


def health_check(request):
    """Return a lightweight status response for uptime checks."""
    return JsonResponse({'status': 'ok'})


def frontend(request):
    """Serve the built SPA shell for known React routes."""
    from django.conf import settings
    from django.http import FileResponse, Http404
    path = settings.BASE_DIR / "frontend" / "dist" / "index.html"
    if not path.is_file():
        raise Http404("Build the React frontend first.")
    response = FileResponse(path.open("rb"), content_type="text/html")
    response["Cache-Control"] = "no-cache"
    return response
