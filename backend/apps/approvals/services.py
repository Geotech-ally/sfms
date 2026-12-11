from apps.approvals.models import ApprovalDecision, ApprovalRecord
from apps.audit.services import record_audit_event


class ApprovalError(Exception):
    """Raised when maker-checker or role authorization fails."""


def process_approval_decision(
    *,
    school,
    resource_type: str,
    resource_id,
    initiator,
    approver,
    decision: str,
    comment: str = "",
    require_maker_checker: bool = True,
) -> ApprovalRecord:
    if require_maker_checker and initiator.id == approver.id:
        raise ApprovalError(
            "Maker-checker control violation: initiator cannot approve or reject their own request."
        )
    if decision not in (ApprovalDecision.APPROVED, ApprovalDecision.REJECTED):
        raise ApprovalError("Invalid approval decision.")

    record = ApprovalRecord.objects.create(
        school=school,
        resource_type=resource_type,
        resource_id=resource_id,
        initiator=initiator,
        approver=approver,
        decision=decision,
        comment=comment,
    )
    record_audit_event(
        actor=approver,
        school=school,
        action=f"{resource_type.upper()}_{decision}",
        resource_type=resource_type,
        resource_id=str(resource_id),
        metadata={"initiator_id": str(initiator.id), "comment": comment},
    )
    return record
