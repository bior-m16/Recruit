import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from ..config import get_settings

# Mirrors the Supabase Storage buckets from the schema pass; paths follow the
# same "<bucket>/<owner_id>/<filename>" convention so the stored keys are
# drop-in compatible when the storage backend moves from local disk to
# Supabase Storage.
BUCKETS = {
    "resumes": {
        "public": False,
        "content_types": {"application/pdf"},
        "max_bytes": 8 * 1024 * 1024,
    },
    "avatars": {
        "public": True,
        "content_types": {"image/png", "image/jpeg", "image/webp"},
        "max_bytes": 4 * 1024 * 1024,
    },
    "company-logos": {
        "public": True,
        "content_types": {"image/png", "image/jpeg", "image/webp", "image/svg+xml"},
        "max_bytes": 4 * 1024 * 1024,
    },
}


class LocalDiskStorage:
    """Filesystem implementation of the storage interface. The router layer
    only ever calls save()/open_path()/is_public(), so a SupabaseStorage
    implementation can replace this class without touching callers."""

    def __init__(self, root: str):
        self.root = Path(root)

    async def save(self, bucket: str, owner_id: str, file: UploadFile) -> str:
        cfg = BUCKETS.get(bucket)
        if cfg is None:
            raise HTTPException(400, "Unknown bucket")
        if file.content_type not in cfg["content_types"]:
            raise HTTPException(400, f"Unsupported file type {file.content_type}")
        data = await file.read()
        if len(data) > cfg["max_bytes"]:
            raise HTTPException(400, "File too large")

        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename or "file")
        key = f"{bucket}/{owner_id}/{uuid.uuid4().hex[:8]}-{safe_name}"
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def open_path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        # Guard against path traversal in the stored key.
        if not str(path).startswith(str(self.root.resolve())):
            raise HTTPException(400, "Invalid file key")
        if not path.is_file():
            raise HTTPException(404, "File not found")
        return path

    @staticmethod
    def bucket_of(key: str) -> str:
        return key.split("/", 1)[0]

    @staticmethod
    def is_public(key: str) -> bool:
        bucket = key.split("/", 1)[0]
        return BUCKETS.get(bucket, {}).get("public", False)


storage = LocalDiskStorage(get_settings().upload_dir)
