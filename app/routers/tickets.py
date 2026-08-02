from datetime import datetime, timedelta, date
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import Ticket, User, NotificationLog
from app.schemas.schemas import TicketCreate, TicketUpdate, TicketOut
from app.services.whatsapp_service import WhatsAppService
from app.security import get_current_user, require_roles, CBS_ROLES, VENDOR_ROLES

router = APIRouter()


def _next_ticket_code(db: Session) -> str:
    last = db.query(Ticket).order_by(Ticket.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    return f"PZB-{next_num:04d}"


def _active_vendor_numbers(db: Session) -> List[str]:
    vendors = db.query(User).filter(
        User.role.in_(["VENDOR_ADMIN", "VENDOR_DEVELOPER"]),
        User.is_active == True,  # noqa: E712
    ).all()
    return [v.phone_number for v in vendors]


def _active_cbs_numbers(db: Session) -> List[str]:
    cbs = db.query(User).filter(
        User.role.in_(["CBS_ADMIN", "CBS_USER"]),
        User.is_active == True,  # noqa: E712
    ).all()
    return [u.phone_number for u in cbs]


@router.get("", response_model=List[TicketOut])
def list_tickets(
    view: str = Query("all", description="all | recent | prev2 | solved | unsolved | progress"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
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
    q = db.query(Ticket)
    now = datetime.utcnow()

    if view == "recent":
        q = q.filter(Ticket.added_at >= now - timedelta(hours=24))
    elif view == "prev2":
        q = q.filter(Ticket.added_at >= now - timedelta(days=2))
    elif view == "solved":
        q = q.filter(Ticket.status == "Solved")
    elif view == "unsolved":
        q = q.filter(Ticket.status == "Unsolved")
    elif view == "progress":
        q = q.filter(Ticket.status == "In Progress")
    elif view != "all":
        raise HTTPException(400, f"Unknown view '{view}'")

    return q.order_by(Ticket.added_at.desc()).all()


@router.post("", response_model=TicketOut)
def create_ticket(
    payload: TicketCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*CBS_ROLES)),
):
    ticket = Ticket(
        ticket_code=_next_ticket_code(db),
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        added_by_user_id=current_user.id,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Notify vendor team on WhatsApp
    whatsapp = WhatsAppService(db)
    whatsapp.notify_ticket_created(ticket, _active_vendor_numbers(db))

    return ticket


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*VENDOR_ROLES)),
):
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(404, "Ticket not found")

    status_changed = payload.status and payload.status != ticket.status
    developer_changed = (
        payload.assigned_developer_id is not None
        and payload.assigned_developer_id != ticket.assigned_developer_id
    )

    if payload.status is not None:
        ticket.status = payload.status
        if payload.status == "Solved":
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
        whatsapp.notify_developer_assigned(ticket, _active_cbs_numbers(db))
    if status_changed:
        whatsapp.notify_status_changed(ticket, _active_cbs_numbers(db) + _active_vendor_numbers(db))

    return ticket


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    return ticket


@router.post("/check-overdue")
def check_overdue_and_alert(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*VENDOR_ROLES, *CBS_ROLES)),
):
    """
    Run this on a schedule (e.g. daily cron / APScheduler job) to flag
    tickets past their expected delivery date and alert the vendor team.
    """
    today = date.today()
    overdue = db.query(Ticket).filter(
        Ticket.expected_delivery_date < today,
        Ticket.status.in_(["Unsolved", "In Progress"]),
    ).all()

    whatsapp = WhatsAppService(db)
    for ticket in overdue:
        whatsapp.notify_overdue(ticket, _active_vendor_numbers(db))

    return {"overdue_count": len(overdue)}
