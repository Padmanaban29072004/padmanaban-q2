from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.security import encrypt_secret
from app.db.session import get_db
from app.models.credential import Credential
from app.models.user import User
from app.schemas.credential import CredentialCreate, CredentialOut

router = APIRouter(prefix="/credentials", tags=["credentials"])


@router.get("", response_model=list[CredentialOut])
async def list_credentials(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CredentialOut]:
    result = await db.execute(
        select(Credential).where(Credential.owner_id == user.id).order_by(Credential.id.desc())
    )
    items = []
    for c in result.scalars().all():
        items.append(
            CredentialOut(
                id=c.id,
                provider=c.provider,
                label=c.label,
                created_at=c.created_at,
                masked_key="********",
            )
        )
    return items


@router.post("", response_model=CredentialOut)
async def create_credential(
    payload: CredentialCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CredentialOut:
    cred = Credential(
        owner_id=user.id,
        provider=payload.provider,
        label=payload.label or payload.provider,
        encrypted_value=encrypt_secret(payload.api_key),
    )
    db.add(cred)
    await db.flush()
    return CredentialOut(
        id=cred.id,
        provider=cred.provider,
        label=cred.label,
        created_at=cred.created_at,
        masked_key="********",
    )


@router.delete("/{credential_id}", status_code=204)
async def delete_credential(
    credential_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(Credential).where(Credential.id == credential_id, Credential.owner_id == user.id)
    )
    cred = result.scalar_one_or_none()
    if not cred:
        raise HTTPException(status_code=404, detail="Credential not found")
    await db.delete(cred)
    await db.flush()
