"""Anonymous workspace resolution for personal API data."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.database import User, Workspace, get_db


DEFAULT_WORKSPACE_ID = "public-workspace"


@dataclass(frozen=True)
class WorkspacePrincipal:
    id: int
    workspace_id: str


def get_workspace(
    workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    db: Session = Depends(get_db),
) -> WorkspacePrincipal:
    key = (
        DEFAULT_WORKSPACE_ID
        if workspace_id is None
        else workspace_id.strip()
    )
    if not key or len(key) > 128:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="X-Workspace-Id must contain between 1 and 128 characters.",
        )

    workspace = db.get(Workspace, key)
    if workspace is None:
        # Existing personal-data tables use an internal user ID as their owner key.
        owner_email = (
            hashlib.sha256(key.encode("utf-8")).hexdigest()
            + "@workspace.invalid"
        )
        owner = db.scalar(select(User).where(User.email == owner_email))
        if owner is None:
            owner = User(
                email=owner_email,
                password_hash=secrets.token_urlsafe(32),
            )
            db.add(owner)
            db.flush()
        workspace = Workspace(id=key, owner_user_id=owner.id)
        db.add(workspace)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            workspace = db.get(Workspace, key)
            if workspace is None:
                raise

    return WorkspacePrincipal(id=workspace.owner_user_id, workspace_id=key)
