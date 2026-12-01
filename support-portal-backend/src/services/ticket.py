import uuid
from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy.orm import Session

from src.core.exceptions import NotFoundException, ValidationException
from src.core.ticket_states import is_valid_transition
from src.models import (
    ActionType,
    AssignmentHistory,
    Customer,
    Department,
    Team,
    ThreadType,
    Ticket,
    TicketMerge,
    TicketStatus,
    TicketThread,
    TicketTimeline,
    User,
    UserRole,
)
from src.repositories.ticket import ticket_repository
from src.schemas.thread import ThreadCreate
from src.schemas.ticket import TicketCreate, TicketUpdate
from src.services.base import BaseService
from src.services.event_bus import event_bus


class TicketService(BaseService[Ticket, TicketCreate, TicketUpdate]):
    def __init__(self):
        super().__init__(ticket_repository)

    def _locked_ticket(self, db, ticket_id, org_id):
        ticket = (
            db.query(Ticket)
            .filter(
                Ticket.id == ticket_id,
                Ticket.organization_id == org_id,
                Ticket.deleted_at.is_(None),
            )
            .with_for_update()
            .first()
        )
        if ticket is None:
            raise NotFoundException("Ticket not found")
        return ticket

    def _validate_targets(
        self,
        db,
        org_id,
        customer_id=None,
        assigned_user_id=None,
        assigned_team_id=None,
        department_id=None,
    ):
        if (
            customer_id is not None
            and not db.query(Customer.id)
            .filter(Customer.id == customer_id, Customer.organization_id == org_id)
            .first()
        ):
            raise ValidationException("Customer must belong to this organization")
        if (
            assigned_user_id is not None
            and not db.query(User.id)
            .filter(
                User.id == assigned_user_id,
                User.organization_id == org_id,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
                User.role.in_([UserRole.OWNER, UserRole.ADMIN, UserRole.AGENT]),
            )
            .first()
        ):
            raise ValidationException("Assignee must be active staff in this organization")
        for model, target in ((Team, assigned_team_id), (Department, department_id)):
            if (
                target is not None
                and not db.query(model.id)
                .filter(
                    model.id == target, model.organization_id == org_id, model.deleted_at.is_(None)
                )
                .first()
            ):
                raise ValidationException("Assignment target must belong to this organization")

    def _create_timeline_event(
        self,
        db: Session,
        ticket_id: uuid.UUID,
        event_type: str,
        actor_user_id: Optional[uuid.UUID] = None,
        event_data: Optional[Dict] = None,
    ):
        event = TicketTimeline(
            ticket_id=ticket_id,
            actor_user_id=actor_user_id,
            event_type=event_type,
            event_data=event_data or {},
        )
        db.add(event)

    def _log_audit(
        self,
        db: Session,
        org_id: uuid.UUID,
        actor_id: uuid.UUID,
        action: ActionType,
        entity_id: uuid.UUID,
        changes: Dict,
    ):
        from src.models import AuditLog

        log = AuditLog(
            organization_id=org_id,
            actor_id=actor_id,
            action_type=action,
            entity_type="Ticket",
            entity_id=entity_id,
            changes_json=changes,
        )
        db.add(log)

    def create_ticket(
        self, db: Session, obj_in: TicketCreate, organization_id: uuid.UUID, actor_id: uuid.UUID
    ) -> Ticket:
        if obj_in.customer_id is None:
            raise ValidationException("A customer is required")
        self._validate_targets(
            db,
            organization_id,
            obj_in.customer_id,
            obj_in.assigned_user_id,
            obj_in.assigned_team_id,
            obj_in.department_id,
        )
        # Generate ticket number if not provided
        if not obj_in.ticket_number:
            obj_in.ticket_number = ticket_repository.generate_ticket_number(db, organization_id)

        ticket = Ticket(**obj_in.model_dump(), organization_id=organization_id)
        db.add(ticket)
        db.flush()

        # Initial Thread Message
        thread_in = ThreadCreate(
            ticket_id=ticket.id,  # type: ignore[arg-type]
            thread_type=ThreadType.CUSTOMER_REPLY,
            body=obj_in.body,
            sender_user_id=obj_in.created_by_id,
        )
        db.add(TicketThread(**thread_in.model_dump()))

        # Timeline and Audit
        self._create_timeline_event(db, ticket.id, "TICKET_CREATED", actor_user_id=actor_id)  # type: ignore[arg-type]
        self._log_audit(
            db,
            organization_id,
            actor_id,
            ActionType.TICKET_CREATED,
            ticket.id,  # type: ignore[arg-type]
            {"status": ticket.status.value},
        )

        db.commit()
        db.refresh(ticket)

        # Dispatch AI routing pipeline asynchronously
        try:
            from src.workers.routing_tasks import route_ticket_task

            route_ticket_task.delay(str(ticket.id))
        except Exception as e:
            import structlog

            structlog.get_logger().warning(
                "Routing task dispatch failed", error=str(e), ticket_id=str(ticket.id)
            )

        # Publish to Event Bus for Webhooks
        event_bus.publish(
            db=db,
            organization_id=organization_id,
            event_type="ticket.created",
            payload={
                "ticket_id": str(ticket.id),
                "ticket_number": ticket.ticket_number,
                "status": ticket.status.value,
                "subject": ticket.subject,
            },
            target_id=str(ticket.id),
            actor_id=actor_id,
        )

        return ticket

    def assign_ticket(
        self,
        db: Session,
        ticket_id: uuid.UUID,
        org_id: uuid.UUID,
        actor_id: uuid.UUID,
        assigned_user_id: Optional[uuid.UUID],
        assigned_team_id: Optional[uuid.UUID],
        preserve_user: bool = False,
        preserve_team: bool = False,
    ) -> Ticket:
        ticket = self._locked_ticket(db, ticket_id, org_id)

        if preserve_user:
            assigned_user_id = ticket.assigned_user_id
        if preserve_team:
            assigned_team_id = ticket.assigned_team_id

        self._validate_targets(
            db, org_id, assigned_user_id=assigned_user_id, assigned_team_id=assigned_team_id
        )
        for assignment_type, old, new in (
            ("AGENT", ticket.assigned_user_id, assigned_user_id),
            ("TEAM", ticket.assigned_team_id, assigned_team_id),
        ):
            if old != new:
                db.add(
                    AssignmentHistory(
                        organization_id=org_id,
                        ticket_id=ticket.id,
                        actor_id=actor_id,
                        assignment_type=assignment_type,
                        old_value_id=old,
                        new_value_id=new,
                        reason="Manual ticket assignment",
                    )
                )
        old_user = str(ticket.assigned_user_id)
        old_team = str(ticket.assigned_team_id)

        ticket.assigned_user_id = assigned_user_id  # type: ignore[assignment]
        ticket.assigned_team_id = assigned_team_id  # type: ignore[assignment]

        # State transition to ASSIGNED if currently NEW or OPEN
        if ticket.status in [TicketStatus.NEW, TicketStatus.OPEN] and (
            assigned_user_id or assigned_team_id
        ):
            ticket.status = TicketStatus.ASSIGNED  # type: ignore[assignment]

        db.add(ticket)

        # Events
        changes = {
            "old_user": old_user,
            "new_user": str(assigned_user_id),
            "old_team": old_team,
            "new_team": str(assigned_team_id),
        }
        self._create_timeline_event(db, ticket.id, "TICKET_ASSIGNED", actor_id, changes)  # type: ignore[arg-type]
        self._log_audit(db, org_id, actor_id, ActionType.TICKET_ASSIGNED, ticket.id, changes)  # type: ignore[arg-type]

        db.commit()
        db.refresh(ticket)
        return ticket

    def update_status(
        self,
        db: Session,
        ticket_id: uuid.UUID,
        org_id: uuid.UUID,
        actor_id: uuid.UUID,
        new_status: TicketStatus,
    ) -> Ticket:
        ticket = self._locked_ticket(db, ticket_id, org_id)

        if ticket.status == new_status:
            return ticket

        if not is_valid_transition(ticket.status, new_status):  # type: ignore[arg-type]
            raise ValidationException(
                f"Invalid state transition from {ticket.status.value} to {new_status.value}"
            )

        old_status = ticket.status
        ticket.status = new_status  # type: ignore[assignment]

        if new_status == TicketStatus.RESOLVED:
            ticket.resolved_at = datetime.now(timezone.utc)  # type: ignore[assignment]
        elif new_status == TicketStatus.CLOSED:
            ticket.closed_at = datetime.now(timezone.utc)  # type: ignore[assignment]

        db.add(ticket)

        changes = {"old_status": old_status.value, "new_status": new_status.value}
        self._create_timeline_event(db, ticket.id, "TICKET_STATUS_CHANGED", actor_id, changes)  # type: ignore[arg-type]
        self._log_audit(db, org_id, actor_id, ActionType.TICKET_STATUS_CHANGED, ticket.id, changes)  # type: ignore[arg-type]

        db.commit()
        db.refresh(ticket)
        return ticket

    def reply(
        self,
        db: Session,
        ticket_id: uuid.UUID,
        org_id: uuid.UUID,
        actor_id: uuid.UUID,
        body: str,
        is_internal: bool = False,
    ) -> Ticket:
        ticket = self._locked_ticket(db, ticket_id, org_id)

        actor = db.query(User).filter(User.id == actor_id, User.organization_id == org_id).first()
        customer_reply = actor is not None and actor.role == UserRole.CUSTOMER
        thread_type = (
            ThreadType.CUSTOMER_REPLY
            if customer_reply
            else (ThreadType.INTERNAL_NOTE if is_internal else ThreadType.AGENT_REPLY)
        )
        thread_in = ThreadCreate(
            ticket_id=ticket.id, thread_type=thread_type, body=body, sender_user_id=actor_id  # type: ignore[arg-type]
        )
        db.add(TicketThread(**thread_in.model_dump()))

        if (
            not customer_reply
            and not is_internal
            and ticket.status
            in [
                TicketStatus.NEW,
                TicketStatus.ASSIGNED,
                TicketStatus.REOPENED,
            ]
        ):
            # Auto transition to pending customer
            self.update_status(db, ticket.id, org_id, actor_id, TicketStatus.PENDING_CUSTOMER)  # type: ignore[arg-type]

        self._create_timeline_event(
            db, ticket.id, "REPLY_ADDED", actor_id, {"is_internal": is_internal}  # type: ignore[arg-type]
        )
        db.commit()
        db.refresh(ticket)
        return ticket

    def merge_tickets(
        self,
        db: Session,
        source_id: uuid.UUID,
        target_id: uuid.UUID,
        org_id: uuid.UUID,
        actor_id: uuid.UUID,
    ) -> Ticket:
        locked = (
            db.query(Ticket)
            .filter(
                Ticket.id.in_([source_id, target_id]),
                Ticket.organization_id == org_id,
                Ticket.deleted_at.is_(None),
            )
            .order_by(Ticket.id)
            .with_for_update()
            .all()
        )
        by_id = {ticket.id: ticket for ticket in locked}
        if source_id not in by_id or target_id not in by_id:
            raise NotFoundException("Ticket not found")
        source_ticket, target_ticket = by_id[source_id], by_id[target_id]
        if source_ticket.customer_id != target_ticket.customer_id:
            raise ValidationException("Only tickets for the same customer can be merged")
        if TicketStatus.CANCELLED in (source_ticket.status, target_ticket.status):
            raise ValidationException("Cancelled tickets cannot be merged")

        if source_id == target_id:
            raise ValidationException("Cannot merge a ticket into itself")

        merge_record = TicketMerge(
            source_ticket_id=source_id, target_ticket_id=target_id, merged_by_id=actor_id
        )
        db.add(merge_record)

        # Soft delete source
        source_ticket.deleted_at = datetime.now(timezone.utc)  # type: ignore[assignment]
        source_ticket.merged_into_id = target_id  # type: ignore[assignment]
        source_ticket.status = TicketStatus.CLOSED  # type: ignore[assignment]
        db.add(source_ticket)

        # Move threads
        from src.models import TicketThread

        db.execute(
            TicketThread.__table__.update()
            .where(TicketThread.ticket_id == source_id)
            .values(ticket_id=target_id)
        )

        self._create_timeline_event(
            db, target_ticket.id, "TICKET_MERGED_IN", actor_id, {"source_id": str(source_id)}  # type: ignore[arg-type]
        )
        self._create_timeline_event(
            db, source_ticket.id, "TICKET_MERGED_OUT", actor_id, {"target_id": str(target_id)}  # type: ignore[arg-type]
        )

        db.commit()
        db.refresh(target_ticket)
        return target_ticket


ticket_service = TicketService()
