from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver

from apps.accounts.models import User
from apps.rbac.services import (
    assign_default_school_role,
    assign_platform_admin_role,
    ensure_rbac_definitions,
    ensure_school_roles,
)
from apps.schools.models import School, SchoolMembership


@receiver(post_save, sender=School)
def create_school_role_definitions(sender, instance, created, **kwargs):
    if created:
        ensure_school_roles(instance)


@receiver(post_save, sender=SchoolMembership)
def assign_membership_role_definition(sender, instance, **kwargs):
    assign_default_school_role(instance)


@receiver(post_save, sender=User)
def assign_platform_admin_role_on_user_save(sender, instance, **kwargs):
    assign_platform_admin_role(instance)


@receiver(post_migrate)
def initialize_rbac(sender, **kwargs):
    if sender.label != "rbac":
        return
    ensure_rbac_definitions()
    ensure_school_roles_for_existing_schools()
    for user in User.objects.filter(is_platform_admin=True):
        assign_platform_admin_role(user)


def ensure_school_roles_for_existing_schools():
    for school in School.objects.all().iterator():
        ensure_school_roles(school)
        for membership in SchoolMembership.objects.filter(
            school=school, role_definition__isnull=True
        ).iterator():
            assign_default_school_role(membership)
