import logging
from typing import List, Optional

import boto3
from botocore.exceptions import ClientError

from config import Settings

logger = logging.getLogger(__name__)


class StorageService:
    """Thin wrapper around boto3 S3 client targeting a MinIO (or any S3-compatible) endpoint."""

    def __init__(self, settings: Settings):
        self.bucket = settings.minio_bucket
        scheme = "https" if settings.minio_secure else "http"
        self._client = boto3.client(
            "s3",
            endpoint_url=f"{scheme}://{settings.minio_endpoint}",
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key,
            region_name="us-east-1",  # MinIO ignores this but boto3 requires it
        )

    # ── Write ─────────────────────────────────────────────────────────────

    def put_file(self, key: str, content: str, metadata: Optional[dict] = None) -> None:
        """Upload UTF-8 text content to *key*."""
        kwargs: dict = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": content.encode("utf-8"),
            "ContentType": "text/markdown; charset=utf-8",
        }
        if metadata:
            kwargs["Metadata"] = {k: str(v) for k, v in metadata.items()}
        self._client.put_object(**kwargs)
        logger.debug("Stored %s (%d bytes)", key, len(content))

    # ── Read ──────────────────────────────────────────────────────────────

    def get_file(self, key: str) -> str:
        """Download and return the UTF-8 content of *key*.

        Raises FileNotFoundError if the object does not exist.
        """
        try:
            resp = self._client.get_object(Bucket=self.bucket, Key=key)
            return resp["Body"].read().decode("utf-8")
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in ("NoSuchKey", "404"):
                raise FileNotFoundError(f"Object not found: {key}") from exc
            raise

    def file_exists(self, key: str) -> bool:
        """Return True if *key* exists in the bucket."""
        try:
            self._client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError:
            return False

    # ── List ──────────────────────────────────────────────────────────────

    def list_entries(self, prefix: str) -> List[dict]:
        """Return immediate children (files + virtual directories) under *prefix*.

        Mirrors Unix ``ls`` semantics: one level deep only.
        """
        resp = self._client.list_objects_v2(
            Bucket=self.bucket,
            Prefix=prefix,
            Delimiter="/",
        )
        entries: List[dict] = []

        # Virtual directories (common prefixes)
        for cp in resp.get("CommonPrefixes", []):
            dir_prefix: str = cp["Prefix"]
            name = dir_prefix.removeprefix(prefix).rstrip("/")
            entries.append(
                {
                    "name": name,
                    "type": "directory",
                    "path": f"/{dir_prefix.rstrip('/')}",
                }
            )

        # Files
        for obj in resp.get("Contents", []):
            if obj["Key"] == prefix:
                continue  # skip the prefix placeholder itself
            name = obj["Key"].removeprefix(prefix)
            entries.append(
                {
                    "name": name,
                    "type": "file",
                    "path": f"/{obj['Key']}",
                    "size": obj["Size"],
                    "last_modified": obj["LastModified"].isoformat(),
                }
            )

        return entries

    def list_all_files(self, prefix: str = "") -> List[str]:
        """Return all object keys recursively under *prefix* (used for grep)."""
        paginator = self._client.get_paginator("list_objects_v2")
        keys: List[str] = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return keys

    # ── Delete ────────────────────────────────────────────────────────────

    def delete_file(self, key: str) -> None:
        """Delete *key* from the bucket."""
        self._client.delete_object(Bucket=self.bucket, Key=key)
        logger.debug("Deleted %s", key)
