
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User, Tenant
from app.schemas.user import UserCreate, UserResponse, UserRoleUpdate
from app.core.security import hash_password
from app.core.permissions import require_role

from app.core.tenant import get_current_tenant_id
from uuid import UUID

from app.core.roles import UserRole


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_role(UserRole.TENANT_ADMIN)),
    db: Session = Depends(get_db),
):

    if payload.role == UserRole.TENANT_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create another tenant administrator through this endpoint",
            )
    
    user = User(
        tenant_id=current_user.tenant_id,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
    )

    db.add(user)

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    return UserResponse(
        id=str(user.id),
        tenant_id=str(user.tenant_id),
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        role=user.role
    )


@router.get(
    "",
    response_model=list[UserResponse]
)
def list_users(
    db: Session = Depends(get_db)
):

    users = db.query(User).order_by(User.email).all()

    return [
        UserResponse(
            id=str(user.id),
            tenant_id=str(user.tenant_id),
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            role=user.role
        )
        for user in users
    ]

@router.get("", response_model=list[UserResponse])
def list_users(
    tenant_id: UUID = Depends(get_current_tenant_id),  # authenticates the user and retrieves their tenant.
    current_user: User = Depends(require_role(UserRole.TENANT_ADMIN)), # checks user role
    db: Session = Depends(get_db),
):
    users = db.query(User).filter(
        User.tenant_id == tenant_id
    ).order_by(User.full_name).all()

    return [
        UserResponse(
            id=str(user.id),
            tenant_id=str(user.tenant_id),
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            role=user.role
        )
        for user in users
    ]

@router.patch("/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: UUID,
    payload: UserRoleUpdate,
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
    db: Session = Depends(get_db),
):
    if payload.role == UserRole.TENANT_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot assign tenant administrator role through this endpoint",
        )

    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,
    ).first()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    user.role = payload.role.value

    db.commit()
    db.refresh(user)

    return UserResponse.model_validate(user)