import enum
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Date, Boolean,
    Enum, ForeignKey, TIMESTAMP, func
)
from sqlalchemy.orm import relationship
from app.database import Base


class ValueEnum(str, enum.Enum):
    """String enum that renders as its value (e.g. "Solved") when formatted."""

    def __str__(self) -> str:
        return self.value


class RoleEnum(ValueEnum):
    CBS_ADMIN = "CBS_ADMIN"
    CBS_USER = "CBS_USER"
    VENDOR_ADMIN = "VENDOR_ADMIN"
    VENDOR_DEVELOPER = "VENDOR_DEVELOPER"


class CategoryEnum(ValueEnum):
    BUG = "Bug"
    NEW_REQUIREMENT = "New Requirement"
    ENHANCEMENT = "Enhancement"


class PriorityEnum(ValueEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class StatusEnum(ValueEnum):
    UNSOLVED = "Unsolved"
    IN_PROGRESS = "In Progress"
    SOLVED = "Solved"
    ON_HOLD = "On Hold"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    phone_number = Column(String(20), nullable=False)
    email = Column(String(150), unique=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(RoleEnum, values_callable=lambda x: [e.value for e in x]), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now())


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_code = Column(String(20), unique=True, nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text)
    category = Column(Enum(CategoryEnum, values_callable=lambda x: [e.value for e in x]), nullable=False)
    priority = Column(Enum(PriorityEnum, values_callable=lambda x: [e.value for e in x]), default=PriorityEnum.MEDIUM, nullable=False)
    status = Column(Enum(StatusEnum, values_callable=lambda x: [e.value for e in x]), default=StatusEnum.UNSOLVED, nullable=False)

    added_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    added_at = Column(DateTime, server_default=func.now())

    assigned_developer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    estimated_days = Column(Integer, nullable=True)
    expected_delivery_date = Column(Date, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    remarks = Column(Text)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())

    added_by = relationship("User", foreign_keys=[added_by_user_id])
    assigned_developer = relationship("User", foreign_keys=[assigned_developer_id])

    # Convenience read-only properties so the API can return names/phone
    # directly on the ticket without the frontend needing a separate lookup.
    @property
    def added_by_name(self):
        return self.added_by.full_name if self.added_by else None

    @property
    def assigned_developer_name(self):
        return self.assigned_developer.full_name if self.assigned_developer else None

    @property
    def assigned_developer_phone(self):
        return self.assigned_developer.phone_number if self.assigned_developer else None


class TicketHistory(Base):
    __tablename__ = "ticket_history"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    changed_by_user_id = Column(Integer, ForeignKey("users.id"))
    field_changed = Column(String(50), nullable=False)
    old_value = Column(String(255))
    new_value = Column(String(255))
    changed_at = Column(DateTime, server_default=func.now())


class NotificationLog(Base):
    __tablename__ = "notification_log"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    event_type = Column(String(30), nullable=False)
    recipient_phone = Column(String(20), nullable=False)
    message_body = Column(Text, nullable=False)
    whatsapp_message_id = Column(String(100))
    delivery_status = Column(String(20), default="PENDING")
    error_message = Column(Text)
    sent_at = Column(DateTime, server_default=func.now())
