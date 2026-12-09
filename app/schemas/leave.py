import uuid
from datetime import date
from pydantic import BaseModel, ConfigDict, Field, field_validator

class LeaveCreate(BaseModel):
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    reason: str | None = None

class LeaveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    status: str
    reason: str | None = None

class TypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    days_per_year: int

class BalanceOut(BaseModel):
    leave_type: str
    remaining_days: int

class LeaveTypeManageIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    days_per_year: int = Field(ge=0)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Leave type name cannot be blank")
        return value

class LeaveBalanceSetIn(BaseModel):
    user_id: uuid.UUID
    leave_type_id: uuid.UUID
    remaining_days: int = Field(ge=0)
