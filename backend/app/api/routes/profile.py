
from fastapi import APIRouter, Depends

from app.core.dependencies import get_current_user
from app.models import User


router = APIRouter(prefix="/profile", tags=["Profile"])


@router.get("/me")
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "full_name": current_user.full_name,
        "is_active": current_user.is_active,
        "role": current_user.role,
        "tenant_id": str(current_user.tenant_id),
    }
