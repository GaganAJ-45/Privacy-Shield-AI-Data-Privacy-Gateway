from django.http import JsonResponse
from django.shortcuts import render


def dashboard(request):
    """Render the initial application dashboard."""
    return render(request, 'dashboard.html')


def health_check(request):
    """Return a lightweight status response for uptime checks."""
    return JsonResponse({'status': 'ok'})
