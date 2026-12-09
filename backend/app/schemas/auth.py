import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.security import MAX_PASSWORD_LENGTH
from app.models import UserRole
from app.schemas.common import StrictRequest


class LoginRequest(StrictRequest):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    # No minimum here: a wrong-but-short password must get the same generic answer.
    password: Annotated[str, StringConstraints(min_length=1, max_length=MAX_PASSWORD_LENGTH)]


class CurrentUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: UserRole
