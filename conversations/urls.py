from django.urls import path
from .views import ConversationListView, ConversationDetailView, ConversationMessagesView

app_name = "conversations"
urlpatterns = [
    path("", ConversationListView.as_view(), name="list"),
    path("<uuid:conversation_id>/", ConversationDetailView.as_view(), name="detail"),
    path("<uuid:conversation_id>/messages/", ConversationMessagesView.as_view(), name="messages"),
]
