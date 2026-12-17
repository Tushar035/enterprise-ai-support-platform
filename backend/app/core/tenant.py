from fastapi import Depends
from app.core.dependencies import get_current_user
from app.models import User

# - get_current_user() validates the Bearer token and loads the user.
# - current_user.tenant_id retrieves the tenant from the database.
# - get_current_tenant_id() provides a reusable tenant context to other APIs.

def get_current_tenant_id(
    current_user: User = Depends(get_current_user),
):
    return current_user.tenant_id
