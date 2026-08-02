from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import RoleEnum, StatusEnum, Ticket
from app.repositories import active_users_by_roles, overdue_tickets_query
from app.schemas.schemas import DeveloperOut

router = APIRouter()


@router.get("/developers", response_model=List[DeveloperOut])
def list_vendor_developers(db: Session = Depends(get_db)):
    """Vendor developers available to assign a ticket to (used by the frontend's assignment dropdown)."""
    return active_users_by_roles(db, [RoleEnum.VENDOR_DEVELOPER.value])


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    def count_with_status(status: StatusEnum) -> int:
        return db.query(Ticket).filter(Ticket.status == status.value).count()

    return {
        "total": db.query(Ticket).count(),
        "unsolved": count_with_status(StatusEnum.UNSOLVED),
        "in_progress": count_with_status(StatusEnum.IN_PROGRESS),
        "solved": count_with_status(StatusEnum.SOLVED),
        "overdue": overdue_tickets_query(db).count(),
    }
