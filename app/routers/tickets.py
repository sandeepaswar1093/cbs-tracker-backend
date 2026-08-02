from datetime import datetime, timedelta, date
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import StatusEnum, Ticket
from app.repositories import (
    CBS_ROLES,
    VENDOR_ROLES,
    active_phone_numbers,
    get_ticket_or_404,
    overdue_tickets_query,
)
from app.schemas.schemas import TicketCreate, TicketUpdate, TicketOut
from app.services.whatsapp_service import WhatsAppService

router = APIRouter()

VIEW_FILTERS = {
    "recent": lambda q, now: q.filter(Ticket.added_at >= now - timedelta(hours=24)),
    "prev2": lambda q, now: q.filter(Ticket.added_at >= now - timedelta(days=2)),
    "solved": lambda q, now: q.filter(Ticket.status == StatusEnum.SOLVED.value),
    "unsolved": lambda q, now: q.filter(Ticket.status == StatusEnum.UNSOLVED.value),
    "progress": lambda q, now: q.filter(Ticket.status == StatusEnum.IN_PROGRESS.value),
    "all": lambda q, now: q,
}


def _next_ticket_code(db: Session) -> str:
    last = db.query(Ticket).order_by(Ticket.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    return f"PZB-{next_num:04d}"


@router.get("", response_model=List[TicketOut])
def list_tickets(
    view: str = Query("all", description="all | recent | prev2 | solved | unsolved | progress"),
    db: Session = Depends(get_db),
):
    """
    Powers all the dropdown filter views from a single endpoint:
    ?view=recent   -> added in the last 24 hours
    ?view=prev2    -> added in the last 2 days
    ?view=all      -> everything
    ?view=solved   -> status = Solved
    ?view=unsolved -> status = Unsolved
    ?view=progress -> status = In Progress
    """
    apply_filter = VIEW_FILTERS.get(view)
    if apply_filter is None:
        raise HTTPException(400, f"Unknown view '{view}'")

    q = apply_filter(db.query(Ticket), datetime.utcnow())
    return q.order_by(Ticket.added_at.desc()).all()


@router.post("", response_model=TicketOut)
def create_ticket(
    payload: TicketCreate,
    added_by_user_id: int,  # in production, take this from the auth token instead
    db: Session = Depends(get_db),
):
    ticket = Ticket(
        ticket_code=_next_ticket_code(db),
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        added_by_user_id=added_by_user_id,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Notify vendor team on WhatsApp
    whatsapp = WhatsAppService(db)
    whatsapp.notify_ticket_created(ticket, active_phone_numbers(db, VENDOR_ROLES))

    return ticket


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    updated_by_user_id: int,  # from auth token in production
    db: Session = Depends(get_db),
):
    ticket = get_ticket_or_404(db, ticket_id)

    status_changed = payload.status and payload.status != ticket.status
    developer_changed = (
        payload.assigned_developer_id is not None
        and payload.assigned_developer_id != ticket.assigned_developer_id
    )

    if payload.status is not None:
        ticket.status = payload.status
        if payload.status == StatusEnum.SOLVED.value:
            ticket.resolved_at = datetime.utcnow()

    if payload.assigned_developer_id is not None:
        ticket.assigned_developer_id = payload.assigned_developer_id

    if payload.estimated_days is not None:
        ticket.estimated_days = payload.estimated_days
        ticket.expected_delivery_date = date.today() + timedelta(days=payload.estimated_days)

    if payload.remarks is not None:
        ticket.remarks = payload.remarks

    db.commit()
    db.refresh(ticket)

    whatsapp = WhatsAppService(db)
    if developer_changed:
        whatsapp.notify_developer_assigned(ticket, active_phone_numbers(db, CBS_ROLES))
    if status_changed:
        whatsapp.notify_status_changed(
            ticket,
            active_phone_numbers(db, CBS_ROLES) + active_phone_numbers(db, VENDOR_ROLES),
        )

    return ticket


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    return get_ticket_or_404(db, ticket_id)


@router.post("/check-overdue")
def check_overdue_and_alert(db: Session = Depends(get_db)):
    """
    Run this on a schedule (e.g. daily cron / APScheduler job) to flag
    tickets past their expected delivery date and alert the vendor team.
    """
    overdue = overdue_tickets_query(db).all()

    whatsapp = WhatsAppService(db)
    recipients = active_phone_numbers(db, VENDOR_ROLES)
    for ticket in overdue:
        whatsapp.notify_overdue(ticket, recipients)

    return {"overdue_count": len(overdue)}
