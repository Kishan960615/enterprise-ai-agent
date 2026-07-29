from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.models import Artifact, new_id


class ArtifactService:
    def __init__(self, session: AsyncSession, root: Path) -> None:
        self.session = session
        self.root = root

    async def create_text(
        self,
        *,
        workspace_id: UUID,
        run_id: UUID,
        created_by: UUID,
        kind: str,
        filename: str,
        content: str,
        media_type: str = "text/markdown",
    ) -> Artifact:
        payload = content.encode()
        artifact_id = new_id()
        storage_key = f"{workspace_id}/{artifact_id}.txt"
        path = self.root / storage_key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        artifact = Artifact(
            id=artifact_id,
            workspace_id=workspace_id,
            run_id=run_id,
            created_by=created_by,
            kind=kind,
            filename=filename,
            media_type=media_type,
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            storage_key=storage_key,
            metadata_json={},
        )
        self.session.add(artifact)
        await self.session.flush()
        return artifact

    def path_for(self, artifact: Artifact) -> Path:
        candidate = (self.root / artifact.storage_key).resolve()
        root = self.root.resolve()
        if root not in candidate.parents:
            raise ValueError("Invalid artifact path")
        return candidate
