"""Permission-scoped ticket collaboration and personal saved views."""

import re
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.authorization import require_all_permissions, require_permission
from src.core.dependencies import get_db
from src.core.exceptions import (
    AuthorizationException,
    ConflictException,
    NotFoundException,
    ValidationException,
)
from src.models import (
    SavedTicketFilter,
    Team,
    ThreadType,
    Ticket,
    TicketLink,
    TicketMention,
    TicketThread,
    TicketTimeline,
    User,
    UserRole,
)
from src.schemas.ticket_tools import (
    MentionNoteCreate,
    SavedFilterCreate,
    SavedFilterResponse,
    TicketLinkCreate,
)
from src.services.ticket import ticket_service

router = APIRouter(prefix="/tickets", tags=["Ticket collaboration"])


@router.get("/assignment-teams")
def assignment_teams(
    actor: User = require_permission("view_tickets"), db: Session = Depends(get_db)
):
    staff(actor)
    teams = (
        db.query(Team)
        .filter(Team.organization_id == actor.organization_id, Team.deleted_at.is_(None))
        .order_by(Team.name, Team.id)
        .limit(200)
        .all()
    )
    return [{"id": str(team.id), "name": team.name} for team in teams]


def staff(actor):
    if actor.role == UserRole.CUSTOMER:
        raise AuthorizationException("Ticket collaboration requires staff access")
    return actor


def words(text):
    ignored = {
        "with",
        "this",
        "that",
        "have",
        "from",
        "your",
        "help",
        "please",
        "need",
        "cannot",
        "ticket",
    }
    return {word for word in re.findall(r"[a-z0-9]{3,}", text.lower()) if word not in ignored}


@router.get("/collaborators")
def collaborators(actor: User = require_permission("view_tickets"), db: Session = Depends(get_db)):
    staff(actor)
    rows = (
        db.query(User)
        .filter(
            User.organization_id == actor.organization_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            User.role.in_([UserRole.OWNER, UserRole.ADMIN, UserRole.AGENT]),
        )
        .order_by(User.display_name, User.id)
        .limit(200)
        .all()
    )
    return [
        {
            "id": str(user.id),
            "name": user.display_name
            or " ".join(filter(None, [user.first_name, user.last_name]))
            or "Staff member",
        }
        for user in rows
    ]


@router.get("/saved-filters", response_model=list[SavedFilterResponse])
def saved_filters(actor: User = require_permission("view_tickets"), db: Session = Depends(get_db)):
    staff(actor)
    return (
        db.query(SavedTicketFilter)
        .filter(
            SavedTicketFilter.organization_id == actor.organization_id,
            SavedTicketFilter.user_id == actor.id,
        )
        .order_by(SavedTicketFilter.created_at.desc())
        .limit(100)
        .all()
    )


@router.post(
    "/saved-filters", response_model=SavedFilterResponse, status_code=status.HTTP_201_CREATED
)
def create_saved_filter(
    body: SavedFilterCreate,
    actor: User = require_permission("view_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    if not body.name.strip():
        raise ValidationException("Saved view name cannot be blank")
    owned = db.query(SavedTicketFilter).filter(
        SavedTicketFilter.organization_id == actor.organization_id,
        SavedTicketFilter.user_id == actor.id,
    )
    if owned.count() >= 100:
        raise ValidationException("A maximum of 100 saved views is supported")
    entry = SavedTicketFilter(
        organization_id=actor.organization_id,
        user_id=actor.id,
        name=body.name.strip(),
        filters_json=body.filters.model_dump(mode="json"),
    )
    db.add(entry)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictException("A saved view with this name already exists") from exc
    db.refresh(entry)
    return entry


@router.delete("/saved-filters/{filter_id}", status_code=204)
def delete_saved_filter(
    filter_id: uuid.UUID,
    actor: User = require_permission("view_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    entry = (
        db.query(SavedTicketFilter)
        .filter(
            SavedTicketFilter.id == filter_id,
            SavedTicketFilter.organization_id == actor.organization_id,
            SavedTicketFilter.user_id == actor.id,
        )
        .first()
    )
    if entry is None:
        raise NotFoundException("Saved view not found")
    db.delete(entry)
    db.commit()


@router.get("/{ticket_id:uuid}/similar")
def similar_tickets(
    ticket_id: uuid.UUID,
    actor: User = require_permission("view_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    current = ticket_service.get_or_404(db, ticket_id, actor.organization_id)
    terms = sorted(words(current.subject))[:8]
    if not terms:
        return {"items": [], "method": "keyword"}
    candidates = (
        db.query(Ticket)
        .filter(
            Ticket.organization_id == actor.organization_id,
            Ticket.deleted_at.is_(None),
            Ticket.merged_into_id.is_(None),
            Ticket.id != ticket_id,
            or_(*(Ticket.subject.ilike(f"%{term}%") for term in terms)),
        )
        .order_by(Ticket.updated_at.desc(), Ticket.id)
        .limit(50)
        .all()
    )
    ranked = sorted(
        candidates, key=lambda item: len(words(item.subject).intersection(terms)), reverse=True
    )[:5]
    return {
        "method": "keyword",
        "items": [
            {
                "id": str(item.id),
                "ticket_number": item.ticket_number,
                "subject": item.subject,
                "status": item.status.value,
                "matching_terms": sorted(words(item.subject).intersection(terms)),
                "potential_duplicate": item.subject.strip().casefold()
                == current.subject.strip().casefold(),
            }
            for item in ranked
        ],
    }


@router.get("/{ticket_id:uuid}/links")
def ticket_links(
    ticket_id: uuid.UUID,
    actor: User = require_permission("view_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    ticket_service.get_or_404(db, ticket_id, actor.organization_id)
    links = (
        db.query(TicketLink, Ticket)
        .join(
            Ticket,
            or_(
                and_(
                    TicketLink.source_ticket_id == ticket_id,
                    Ticket.id == TicketLink.target_ticket_id,
                ),
                and_(
                    TicketLink.target_ticket_id == ticket_id,
                    Ticket.id == TicketLink.source_ticket_id,
                ),
            ),
        )
        .filter(
            TicketLink.organization_id == actor.organization_id,
            Ticket.organization_id == actor.organization_id,
            Ticket.deleted_at.is_(None),
        )
        .order_by(TicketLink.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": str(link.id),
            "ticket_id": str(ticket.id),
            "ticket_number": ticket.ticket_number,
            "subject": ticket.subject,
            "link_type": link.link_type,
        }
        for link, ticket in links
    ]


@router.post("/{ticket_id:uuid}/links")
def create_ticket_link(
    ticket_id: uuid.UUID,
    body: TicketLinkCreate,
    actor: User = require_all_permissions("view_tickets", "reply_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    if ticket_id == body.target_ticket_id:
        raise ValidationException("A ticket cannot link to itself")
    ticket_service.get_or_404(db, ticket_id, actor.organization_id)
    ticket_service.get_or_404(db, body.target_ticket_id, actor.organization_id)
    source, target = sorted([ticket_id, body.target_ticket_id], key=str)
    pair = [
        TicketLink.organization_id == actor.organization_id,
        TicketLink.source_ticket_id == source,
        TicketLink.target_ticket_id == target,
        TicketLink.link_type == body.link_type,
    ]
    existing = db.query(TicketLink).filter(*pair).first()
    if existing is None:
        existing = TicketLink(
            organization_id=actor.organization_id,
            source_ticket_id=source,
            target_ticket_id=target,
            link_type=body.link_type,
            created_by_id=actor.id,
        )
        db.add(existing)
        db.add(
            TicketTimeline(
                ticket_id=ticket_id,
                actor_user_id=actor.id,
                event_type="TICKET_LINKED",
                event_data={
                    "target_ticket_id": str(body.target_ticket_id),
                    "link_type": body.link_type,
                },
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.query(TicketLink).filter(*pair).first()
            if existing is None:
                raise ConflictException("Ticket link could not be created") from None
    return {"id": str(existing.id), "link_type": existing.link_type}


@router.delete("/{ticket_id:uuid}/links/{link_id}", status_code=204)
def delete_ticket_link(
    ticket_id: uuid.UUID,
    link_id: uuid.UUID,
    actor: User = require_all_permissions("view_tickets", "reply_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    ticket_service.get_or_404(db, ticket_id, actor.organization_id)
    link = (
        db.query(TicketLink)
        .filter(
            TicketLink.id == link_id,
            TicketLink.organization_id == actor.organization_id,
            or_(TicketLink.source_ticket_id == ticket_id, TicketLink.target_ticket_id == ticket_id),
        )
        .first()
    )
    if link is None:
        raise NotFoundException("Ticket link not found")
    db.delete(link)
    db.add(
        TicketTimeline(ticket_id=ticket_id, actor_user_id=actor.id, event_type="TICKET_UNLINKED")
    )
    db.commit()


@router.post("/{ticket_id:uuid}/mention-note", status_code=201)
def mention_note(
    ticket_id: uuid.UUID,
    body: MentionNoteCreate,
    actor: User = require_all_permissions("view_tickets", "reply_tickets"),
    db: Session = Depends(get_db),
):
    staff(actor)
    ticket_service.get_or_404(db, ticket_id, actor.organization_id)
    if not body.body.strip():
        raise ValidationException("An internal note cannot be blank")
    user_ids = set(body.user_ids)
    authorized = (
        db.query(User.id)
        .filter(
            User.id.in_(user_ids),
            User.organization_id == actor.organization_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            User.role.in_([UserRole.OWNER, UserRole.ADMIN, UserRole.AGENT]),
        )
        .all()
    )
    if {row[0] for row in authorized} != user_ids:
        raise ValidationException("Mention targets must be active staff in this organization")
    thread = TicketThread(
        ticket_id=ticket_id,
        thread_type=ThreadType.INTERNAL_NOTE,
        sender_user_id=actor.id,
        body=body.body.strip(),
    )
    db.add(thread)
    db.flush()
    for user_id in user_ids:
        db.add(
            TicketMention(
                organization_id=actor.organization_id,
                ticket_id=ticket_id,
                thread_id=thread.id,
                mentioned_user_id=user_id,
                created_by_id=actor.id,
            )
        )
    db.add(
        TicketTimeline(
            ticket_id=ticket_id,
            actor_user_id=actor.id,
            event_type="STAFF_MENTIONED",
            event_data={"user_ids": [str(id) for id in user_ids]},
        )
    )
    db.commit()
    return {"thread_id": str(thread.id), "mentioned_user_ids": [str(id) for id in user_ids]}


@router.get("/mentions")
def my_mentions(actor: User = require_permission("view_tickets"), db: Session = Depends(get_db)):
    staff(actor)
    rows = (
        db.query(TicketMention, Ticket, TicketThread)
        .join(Ticket, TicketMention.ticket_id == Ticket.id)
        .join(TicketThread, TicketMention.thread_id == TicketThread.id)
        .filter(
            TicketMention.organization_id == actor.organization_id,
            TicketMention.mentioned_user_id == actor.id,
            Ticket.organization_id == actor.organization_id,
            Ticket.deleted_at.is_(None),
            TicketThread.ticket_id == Ticket.id,
            TicketThread.thread_type == ThreadType.INTERNAL_NOTE,
        )
        .order_by(TicketMention.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": str(mention.id),
            "ticket_id": str(ticket.id),
            "ticket_number": ticket.ticket_number,
            "subject": ticket.subject,
            "body": thread.body,
            "created_at": mention.created_at,
        }
        for mention, ticket, thread in rows
    ]
