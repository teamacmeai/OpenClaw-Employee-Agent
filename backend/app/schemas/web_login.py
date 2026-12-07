from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class MeResponse(BaseModel):
    employee_id: UUID
    display_name: str
    access_role: str


class WebLoginCodeResponse(BaseModel):
    code: str
    expires_at: datetime


class WebLoginRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class WebLoginEmployee(BaseModel):
    id: UUID
    display_name: str
    access_role: str


class WebLoginResponse(BaseModel):
    user_token: str
    expires_at: datetime
    employee: WebLoginEmployee
    access_role: str
