
from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):

    email: EmailStr

    full_name: str = Field(
        min_length=2,
        max_length=160
    )

    password: str = Field(
        min_length=12,
        max_length=128
    )


class UserResponse(BaseModel):

    id: str
    email: EmailStr
    full_name: str
    is_active: bool
