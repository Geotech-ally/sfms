from django.contrib import admin

from apps.rbac.models import PermissionDefinition, PlatformRoleAssignment, RoleDefinition


@admin.register(PermissionDefinition)
class PermissionDefinitionAdmin(admin.ModelAdmin):
    list_display = ("code", "scope", "is_active")
    search_fields = ("code", "description")
    list_filter = ("scope", "is_active")


@admin.register(RoleDefinition)
class RoleDefinitionAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "scope", "school", "dashboard_key", "is_active")
    search_fields = ("name", "code")
    list_filter = ("scope", "is_active", "is_system")
    filter_horizontal = ("permissions",)


@admin.register(PlatformRoleAssignment)
class PlatformRoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "role")
    search_fields = ("user__email", "role__code")
