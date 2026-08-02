from datetime import date
from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import Ticket, User
from app.schemas.schemas import DeveloperOut
from app.security import get_current_user

router = APIRouter()


@router.get("/developers", response_model=List[DeveloperOut])
def list_vendor_developers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Vendor developers available to assign a ticket to (used by the frontend's assignment dropdown)."""
    return db.query(User).filter(
        User.role == "VENDOR_DEVELOPER",
        User.is_active == True,  # noqa: E712
    ).all()


@router.get("/summary")
def summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    total = db.query(Ticket).count()
    unsolved = db.query(Ticket).filter(Ticket.status == "Unsolved").count()
    in_progress = db.query(Ticket).filter(Ticket.status == "In Progress").count()
    solved = db.query(Ticket).filter(Ticket.status == "Solved").count()
    overdue = db.query(Ticket).filter(
        Ticket.expected_delivery_date < date.today(),
        Ticket.status.in_(["Unsolved", "In Progress"]),
    ).count()

    return {
        "total": total,
        "unsolved": unsolved,
        "in_progress": in_progress,
        "solved": solved,
        "overdue": overdue,
    }
