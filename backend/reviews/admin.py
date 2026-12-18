from django.contrib import admin, messages
from django.utils import timezone

from accounts.models import UserRole
from .models import Rating


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = (
        "rating_id",
        "task",
        "reviewer",
        "reviewee",
        "reviewer_role",
        "score",
        "is_visible",
        "created_at",
        "moderated_at",
    )
    list_filter = ("is_visible", "reviewer_role", "score", "created_at")
    search_fields = (
        "reviewer__full_name",
        "reviewee__full_name",
        "task__title",
        "comment",
    )
    ordering = ("-created_at", "-rating_id")
    readonly_fields = (
        "rating_id",
        "task",
        "reviewer",
        "reviewee",
        "reviewer_role",
        "score",
        "comment",
        "created_at",
        "is_visible",
        "moderated_by",
        "moderated_at",
    )
    actions = ("hide_selected_ratings", "unhide_selected_ratings")

    @staticmethod
    def _is_admin_user(user):
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and UserRole.objects.filter(
                user_id=user.pk,
                role__code="ADMIN",
            ).exists()
        )

    def has_module_permission(self, request):
        return self._is_admin_user(request.user)

    def has_view_permission(self, request, obj=None):
        return self._is_admin_user(request.user)

    def has_change_permission(self, request, obj=None):
        return self._is_admin_user(request.user)

    @admin.action(description="Hide selected reviews from public profiles")
    def hide_selected_ratings(self, request, queryset):
        updated = queryset.filter(is_visible=True).update(
            is_visible=False,
            moderated_by=request.user,
            moderated_at=timezone.now(),
        )
        self.message_user(
            request,
            f"{updated} review(s) hidden.",
            level=messages.SUCCESS,
        )

    @admin.action(description="Unhide selected reviews on public profiles")
    def unhide_selected_ratings(self, request, queryset):
        updated = queryset.filter(is_visible=False).update(
            is_visible=True,
            moderated_by=request.user,
            moderated_at=timezone.now(),
        )
        self.message_user(
            request,
            f"{updated} review(s) made visible.",
            level=messages.SUCCESS,
        )

    def save_model(self, request, obj, form, change):
        # Moderation is performed only through the explicit hide/unhide actions.
        # Do not call Rating.save(), which intentionally rejects edits.
        if not change:
            super().save_model(request, obj, form, change)

    def has_add_permission(self, request):
        # Ratings must be created by an authenticated task party through the API.
        return False

    def has_delete_permission(self, request, obj=None):
        # Keep submitted ratings; moderation is hide/unhide only.
        return False
