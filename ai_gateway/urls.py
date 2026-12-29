from django.urls import path

from ai_gateway.views import process_message_view

urlpatterns = [
    path("process/", process_message_view, name="process-message"),
]
