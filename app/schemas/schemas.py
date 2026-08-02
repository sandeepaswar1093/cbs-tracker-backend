from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Base for schemas returned straight from SQLAlchemy objects."""

    model_config = ConfigDict(from_attributes=True)


class TicketCreate(BaseModel):
    title: str
    description: Optional[str] = None
    category: str          # "Bug" | "New Requirement" | "Enhancement"
    priority: str = "Medium"


class TicketUpdate(BaseModel):
    status: Optional[str] = None
    assigned_developer_id: Optional[int] = None
    estimated_days: Optional[int] = None
    remarks: Optional[str] = None


class TicketOut(ORMModel):
    id: int
    ticket_code: str
    title: str
    description: Optional[str]
    category: str
    priority: str
    status: str
    added_by_user_id: int
    added_at: datetime
    assigned_developer_id: Optional[int]
    estimated_days: Optional[int]
    expected_delivery_date: Optional[date]
    resolved_at: Optional[datetime]
    remarks: Optional[str]
    added_by_name: Optional[str] = None
    assigned_developer_name: Optional[str] = None
    assigned_developer_phone: Optional[str] = None


class DeveloperOut(ORMModel):
    id: int
    full_name: str
    phone_number: str


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str
