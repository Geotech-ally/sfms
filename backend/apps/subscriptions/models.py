from django.db import models

from apps.schools.models import School
from apps.tenants.models import UUIDModel


class BillingCycle(models.TextChoices):
    MONTHLY = "MONTHLY", "Monthly"
    ANNUAL = "ANNUAL", "Annual"


class SubscriptionStatus(models.TextChoices):
    TRIAL = "TRIAL", "Trial"
    ACTIVE = "ACTIVE", "Active"
    GRACE_PERIOD = "GRACE_PERIOD", "Grace Period"
    SUSPENDED = "SUSPENDED", "Suspended"


class SubscriptionPlan(UUIDModel):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=32, unique=True)
    monthly_price_kes = models.DecimalField(max_digits=19, decimal_places=4)
    annual_price_kes = models.DecimalField(max_digits=19, decimal_places=4)
    max_students = models.PositiveIntegerField(default=500)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "subscription_plans"
        ordering = ["monthly_price_kes"]


class SchoolSubscription(UUIDModel):
    """Subscription lifecycle; suspension restricts access without deleting financial records."""

    school = models.OneToOneField(
        School, on_delete=models.PROTECT, related_name="subscription"
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    billing_cycle = models.CharField(
        max_length=16, choices=BillingCycle.choices, default=BillingCycle.ANNUAL
    )
    status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.TRIAL,
        db_index=True,
    )
    current_period_start = models.DateField()
    current_period_end = models.DateField()

    class Meta:
        db_table = "school_subscriptions"


class SubscriptionInvoice(UUIDModel):
    subscription = models.ForeignKey(
        SchoolSubscription, on_delete=models.PROTECT, related_name="invoices"
    )
    invoice_number = models.CharField(max_length=64, unique=True)
    amount_kes = models.DecimalField(max_digits=19, decimal_places=4)
    due_date = models.DateField()
    is_paid = models.BooleanField(default=False)

    class Meta:
        db_table = "subscription_invoices"
        ordering = ["-due_date"]
