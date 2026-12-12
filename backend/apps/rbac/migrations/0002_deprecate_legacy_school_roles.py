from django.db import migrations

RETIRED_ROLE_CODES = {
    "TEACHER",
    "DEPUTY_PRINCIPAL",
    "PARENT",
    "CASHIER",
    "ACCOUNTS_CLERK",
}
FINANCE_ASSISTANT_PERMISSIONS = {
    "students.view",
    "fees.view",
    "invoices.view",
    "payments.view",
    "payments.record",
    "receipts.issue",
    "dashboard.finance_assistant.view",
}
FINANCE_ASSISTANT_PERMISSION_DESCRIPTIONS = {
    "students.view": "View permitted student records.",
    "fees.view": "View fee structures and financial statements.",
    "invoices.view": "View permitted invoices.",
    "payments.view": "View permitted payment history.",
    "payments.record": "Record verified payment transactions.",
    "receipts.issue": "Issue receipts for recorded payments.",
    "dashboard.finance_assistant.view": "View finance assistant dashboard.",
}
NEW_PERMISSIONS = {
    "budgets.approve": "Approve budgets subject to school approval controls.",
    "dashboard.finance_assistant.view": "View finance assistant dashboard.",
}
CORE_ROLE_PERMISSIONS = {
    "SCHOOL_ADMIN": {
        "users.manage",
        "roles.view",
        "roles.assign",
        "school.settings.manage",
        "dashboard.school_admin.view",
    },
    "PRINCIPAL": {
        "students.view",
        "fees.view",
        "invoices.view",
        "payments.view",
        "expenses.view",
        "expenses.approve",
        "budgets.view",
        "budgets.approve",
        "reports.financial.view",
        "reports.management.view",
        "audit.view",
        "dashboard.management.view",
        "dashboard.principal.view",
    },
    "BURSAR": {
        "students.view",
        "fees.view",
        "fees.manage",
        "invoices.view",
        "invoices.create",
        "payments.view",
        "payments.record",
        "payments.allocate",
        "receipts.issue",
        "expenses.view",
        "expenses.create",
        "expenses.submit",
        "suppliers.manage",
        "budgets.view",
        "reports.financial.view",
        "dashboard.bursar.view",
        "dashboard.finance.view",
    },
    "ACCOUNTANT": {
        "accounting.view",
        "accounting.accounts.manage",
        "accounting.journal.create",
        "accounting.journal.post",
        "accounting.period.manage",
        "bank.reconciliation.manage",
        "reports.financial.view",
        "budgets.view",
        "dashboard.accounting.view",
    },
    "FINANCE_ASSISTANT": FINANCE_ASSISTANT_PERMISSIONS,
    "AUDITOR": {
        "accounting.view",
        "fees.view",
        "invoices.view",
        "payments.view",
        "expenses.view",
        "budgets.view",
        "reports.financial.view",
        "audit.view",
        "dashboard.audit.view",
    },
}
PERMISSION_DESCRIPTIONS = {
    "budgets.approve": "Approve budgets subject to school approval controls.",
    "dashboard.finance_assistant.view": "View finance assistant dashboard.",
}


def migrate_role_catalogue(apps, schema_editor):
    RoleDefinition = apps.get_model("rbac", "RoleDefinition")
    PermissionDefinition = apps.get_model("rbac", "PermissionDefinition")
    School = apps.get_model("schools", "School")
    database = schema_editor.connection.alias

    RoleDefinition.objects.using(database).filter(
        scope="SCHOOL",
        is_system=True,
        code__in=RETIRED_ROLE_CODES,
    ).update(is_active=False)

    for code, description in {**NEW_PERMISSIONS, **PERMISSION_DESCRIPTIONS}.items():
        PermissionDefinition.objects.using(database).get_or_create(
            code=code,
            defaults={
                "description": description,
                "scope": "SCHOOL",
                "is_active": True,
            },
        )

    permissions = {}
    for code in set().union(*CORE_ROLE_PERMISSIONS.values()):
        permission, _ = PermissionDefinition.objects.using(database).get_or_create(
            code=code,
            defaults={
                "description": FINANCE_ASSISTANT_PERMISSION_DESCRIPTIONS.get(
                    code, PERMISSION_DESCRIPTIONS.get(code, code)
                ),
                "scope": "SCHOOL",
                "is_active": True,
            },
        )
        permissions[code] = permission
    for school in School.objects.using(database).all().iterator():
        role, _ = RoleDefinition.objects.using(database).get_or_create(
            school_id=school.pk,
            scope="SCHOOL",
            code="FINANCE_ASSISTANT",
            defaults={
                "name": "Finance Assistant",
                "dashboard_key": "finance_assistant",
                "is_system": True,
                "is_active": True,
            },
        )
        role.name = "Finance Assistant"
        role.dashboard_key = "finance_assistant"
        role.is_system = True
        role.is_active = True
        role.save(
            using=database,
            update_fields=["name", "dashboard_key", "is_system", "is_active", "updated_at"],
        )
    for school_role in RoleDefinition.objects.using(database).filter(
        scope="SCHOOL",
        is_system=True,
        is_active=True,
        code__in=CORE_ROLE_PERMISSIONS,
    ):
        school_role.permissions.set(
            permissions[code] for code in CORE_ROLE_PERMISSIONS[school_role.code]
        )


def reverse_role_catalogue(apps, schema_editor):
    RoleDefinition = apps.get_model("rbac", "RoleDefinition")
    PermissionDefinition = apps.get_model("rbac", "PermissionDefinition")
    database = schema_editor.connection.alias
    RoleDefinition.objects.using(database).filter(
        scope="SCHOOL", code="FINANCE_ASSISTANT"
    ).update(is_active=False)
    RoleDefinition.objects.using(database).filter(
        scope="SCHOOL", is_system=True, code__in=RETIRED_ROLE_CODES
    ).update(is_active=True)
    PermissionDefinition.objects.using(database).filter(
        code__in=NEW_PERMISSIONS
    ).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [
        ("rbac", "0001_initial"),
        ("schools", "0003_alter_schoolmembership_role_and_more"),
    ]

    operations = [
        migrations.RunPython(migrate_role_catalogue, reverse_role_catalogue),
    ]
