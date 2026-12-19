
from fastapi import APIRouter, Depends
from sqlalchemy import select, func, case, and_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User, Ticket
from app.core.dependencies import get_current_user
from app.core.permissions import require_role
from app.core.roles import UserRole
from app.schemas.agent import (
    AgentWorkloadItem,
    AgentWorkloadResponse,
)

router = APIRouter()


@router.get(
    "/agents/workload",
    response_model=AgentWorkloadResponse,
    tags=["Agents"],
)
def get_agent_workload(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
):
    statement = (
        select(
            User.id.label("agent_id"),
            User.full_name.label("agent_name"),

            func.count(Ticket.id).label("total_assigned"),

            func.coalesce(
                func.sum(
                    case(
                        (Ticket.status == "open", 1),
                        else_=0,
                    )
                ),
                0,
            ).label("open_tickets"),

            func.coalesce(
                func.sum(
                    case(
                        (Ticket.status == "in_progress", 1),
                        else_=0,
                    )
                ),
                0,
            ).label("in_progress_tickets"),
        )
        .select_from(User)
        .outerjoin(
            Ticket,
            and_(
                Ticket.assigned_to == User.id,
                Ticket.tenant_id == User.tenant_id,
            ),
        )
        .where(
            User.tenant_id == current_user.tenant_id,
            User.role == UserRole.SUPPORT_AGENT.value,
            User.is_active.is_(True),
        )
        .group_by(User.id, User.full_name)
        .order_by(User.full_name)
    )

    results = db.execute(statement).all()

    items = [
        AgentWorkloadItem(
            agent_id=row.agent_id,
            agent_name=row.agent_name,
            total_assigned=row.total_assigned,
            open_tickets=row.open_tickets,
            in_progress_tickets=row.in_progress_tickets,
        )
        for row in results
    ]

    return AgentWorkloadResponse(
        items=items,
        total_agents=len(items),
    )
