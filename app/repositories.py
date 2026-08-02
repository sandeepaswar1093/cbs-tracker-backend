"""Shared query helpers used by the routers.

Keeps the role/status filters and the "fetch or 404" patterns in one place so
the routers do not each re-implement them.
"""

from datetime import date
from typing import List, Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Query, Session

from app.models.models import RoleEnum, StatusEnum, Ticket, User

VENDOR_ROLES: Sequence[str] = (RoleEnum.VENDOR_ADMIN.value, RoleEnum.VENDOR_DEVELOPER.value)
CBS_ROLES: Sequence[str] = (RoleEnum.CBS_ADMIN.value, RoleEnum.CBS_USER.value)
OPEN_STATUSES: Sequence[str] = (StatusEnum.UNSOLVED.value, StatusEnum.IN_PROGRESS.value)


def active_users_by_roles(db: Session, roles: Sequence[str]) -> List[User]:
    return db.query(User).filter(
        User.role.in_(list(roles)),
        User.is_active.is_(True),
    ).all()


def active_phone_numbers(db: Session, roles: Sequence[str]) -> List[str]:
    return [user.phone_number for user in active_users_by_roles(db, roles)]


def get_ticket_or_404(db: Session, ticket_id: int) -> Ticket:
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    return ticket


def overdue_tickets_query(db: Session, today: date | None = None) -> Query:
    return db.query(Ticket).filter(
        Ticket.expected_delivery_date < (today or date.today()),
        Ticket.status.in_(list(OPEN_STATUSES)),
    )
