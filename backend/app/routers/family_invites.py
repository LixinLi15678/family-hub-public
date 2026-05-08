"""
Backward-compatible family invite routes.

The canonical family APIs are /families and /families/join.  These routes keep
older clients/tests working without changing the underlying family rules.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.family import Family
from app.models.user import User
from app.schemas.common import SuccessResponse
from app.schemas.family import FamilyResponse, FamilyMemberResponse
from app.utils.security import get_current_user
from app.utils.seed_data import seed_family_defaults

router = APIRouter(prefix="/family-invites", tags=["Family Invites"])


@router.post("/generate", response_model=SuccessResponse[dict])
async def generate_family_invite(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current family's invite code for older clients."""
    if not current_user.family_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You are not in any family")
    if current_user.role not in {"admin", "super_admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admin can generate invite code")

    result = await db.execute(select(Family).where(Family.id == current_user.family_id))
    family = result.scalar_one_or_none()
    if not family:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family not found")

    return SuccessResponse(data={"invite_code": family.invite_code}, message="获取成功")


@router.post("/join/{invite_code}", response_model=SuccessResponse[FamilyResponse])
async def join_family_by_invite(
    invite_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Join a family by invite code for older clients."""
    if current_user.family_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are already in a family")

    result = await db.execute(
        select(Family)
        .options(selectinload(Family.members))
        .where(Family.invite_code == invite_code)
    )
    family = result.scalar_one_or_none()
    if not family:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid invite code")

    current_user.family_id = family.id
    current_user.role = "member"
    await db.flush()
    await db.refresh(family)

    # Idempotent; ensures defaults exist for families created through older flows.
    await seed_family_defaults(db, family.id)

    response = FamilyResponse.model_validate(family)
    response.members = [FamilyMemberResponse.model_validate(m) for m in family.members]
    return SuccessResponse(data=response, message="成功加入家庭")
