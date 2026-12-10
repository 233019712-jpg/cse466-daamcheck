from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ["user","role","organization","created_at"]
    list_filter = ["role","created_at"]
    search_fields = ["user__username","organization"]
    date_hierarchy = "created_at"


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    fields = ["role", "organization"]
    verbose_name = verbose_name_plural = "DaamCheck profile"


User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class DaamCheckUserAdmin(UserAdmin):
    inlines = [UserProfileInline]
    list_display = [*UserAdmin.list_display, "profile_role"]
    list_select_related = ["userprofile"]

    @admin.display(description="Role", ordering="userprofile__role")
    def profile_role(self, obj):
        profile = getattr(obj, "userprofile", None)
        return profile.get_role_display() if profile else "—"

    def get_inline_instances(self, request, obj=None):
        # The post_save signal creates the profile when a user is added, so the
        # inline only appears on the change page (avoids a duplicate profile row).
        return super().get_inline_instances(request, obj) if obj is not None else []
