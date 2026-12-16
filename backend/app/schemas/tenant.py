
from pydantic import BaseModel, Field

# Data accepted when creating a tenant
class TenantCreate(BaseModel):

    name: str = Field(
        min_length=2,
        max_length=160
    )

    slug: str = Field(
        min_length=2,
        max_length=80,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
    )

# Data returned after creating a tenant
class TenantResponse(BaseModel):

    id: str
    name: str
    slug: str
    status: str