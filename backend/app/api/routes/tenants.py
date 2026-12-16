
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Tenant
from app.schemas.tenant import TenantCreate, TenantResponse

router = APIRouter(
    prefix="/tenants",
    tags=["Tenants"]
)

@router.post(
    "",
    response_model=TenantResponse,
    status_code=status.HTTP_201_CREATED
)
def create_tenant(
    payload: TenantCreate,
    db: Session = Depends(get_db)
):

    # Step 1: Create the Python object
    tenant = Tenant(
        name=payload.name,
        slug=payload.slug
    )

    # Step 2: Add the object to the database session
    db.add(tenant)

    try:

        # Step 3: Save the transaction
        db.commit()

        # Step 4: Refresh the object with database-generated values
        db.refresh(tenant)

    except IntegrityError:

        # Step 5: Undo the failed transaction
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A tenant with this slug already exists"
        )

    # Step 6: Return the created tenant
    return TenantResponse(
        id=str(tenant.id),
        name=tenant.name,
        slug=tenant.slug,
        status=tenant.status
    )

@router.get(
    "",
    response_model=list[TenantResponse]
)
def list_tenants(
    db: Session = Depends(get_db)
):

    tenants = db.query(Tenant).order_by(Tenant.name).all()

    return [
        TenantResponse(
            id=str(tenant.id),
            name=tenant.name,
            slug=tenant.slug,
            status=tenant.status
        )
        for tenant in tenants
    ]