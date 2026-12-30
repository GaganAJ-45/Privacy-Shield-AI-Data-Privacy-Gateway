from django.contrib import admin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "created_at", "updated_at")
    search_fields = ("=user__email", "=user__username")
    autocomplete_fields = ("user",)
    readonly_fields = ("terms_accepted_at", "created_at", "updated_at")

    def get_readonly_fields(self, request, obj=None):
        # An existing profile and its consent history must stay with its owner.
        return self.readonly_fields + (("user",) if obj else ())
