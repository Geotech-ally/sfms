import uuid

from django.db import models

from .context import get_current_school_id


class UUIDModel(models.Model):
    """Abstract base model with UUID primary key and audit timestamps."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantAwareQuerySet(models.QuerySet):
    def for_school(self, school_id: uuid.UUID):
        return self.filter(school_id=school_id)


class TenantAwareManager(models.Manager):
    """
    Fail-closed tenant manager:
    - When a school context is active, filters automatically to that school.
    - When no school context is active, returns an empty queryset to prevent accidental cross-tenant reads.
    - Platform-level services must explicitly call `.unscoped()` when cross-tenant access is authorized.
    """

    def get_queryset(self) -> TenantAwareQuerySet:
        qs = TenantAwareQuerySet(self.model, using=self._db)
        school_id = get_current_school_id()
        if school_id is None:
            return qs.none()
        return qs.filter(school_id=school_id)

    def unscoped(self) -> TenantAwareQuerySet:
        return TenantAwareQuerySet(self.model, using=self._db)


class TenantAwareModel(UUIDModel):
    """Abstract base model for all school-owned financial and administrative entities."""

    school = models.ForeignKey(
        "schools.School",
        on_delete=models.PROTECT,
        related_name="%(app_label)s_%(class)s_set",
        db_index=True,
    )

    objects = TenantAwareManager()
    unscoped_objects = models.Manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        active_school_id = get_current_school_id()
        if self.school_id is None and active_school_id is not None:
            self.school_id = active_school_id
        if self.school_id is None:
            raise ValueError("TenantAwareModel cannot be saved without a school_id.")
        if active_school_id is not None and self.school_id != active_school_id:
            raise PermissionError("Cross-tenant write blocked: model school_id does not match active tenant context.")
        super().save(*args, **kwargs)
