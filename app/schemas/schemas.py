from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel, Field
from typing_extensions import Literal

CategoryLiteral = Literal["Bug", "New Requirement", "Enhancement"]
PriorityLiteral = Literal["Low", "Medium", "High", "Critical"]
StatusLiteral = Literal["Unsolved", "In Progress", "Solved", "On Hold"]


class TicketCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    category: CategoryLiteral
    priority: PriorityLiteral = "Medium"


class TicketUpdate(BaseModel):
    status: Optional[StatusLiteral] = None
    assigned_developer_id: Optional[int] = None
    estimated_days: Optional[int] = Field(default=None, ge=0, le=3650)
    remarks: Optional[str] = None


class TicketOut(BaseModel):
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

    class Config:
        from_attributes = True


class DeveloperOut(BaseModel):
    id: int
    full_name: str
    phone_number: str

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str
