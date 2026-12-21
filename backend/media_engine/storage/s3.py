from __future__ import annotations

from dataclasses import dataclass

import boto3
from botocore.config import Config

from config.settings import settings

from backend.media_engine.storage.base import (
    MediaStorage, check_media_write, sanitize_key)


@dataclass(frozen=True)
class S3Config:
    endpoint_url: str | None
    region: str | None
    bucket: str
    access_key_id: str
    secret_access_key: str
    public_base_url: str | None = None


class S3MediaStorage(MediaStorage):
    def __init__(self, cfg: S3Config) -> None:
        self._cfg = cfg
        self._client = boto3.client(
            "s3",
            endpoint_url=cfg.endpoint_url or None,
            region_name=cfg.region or None,
            aws_access_key_id=cfg.access_key_id,
            aws_secret_access_key=cfg.secret_access_key,
            config=Config(connect_timeout=5, read_timeout=20, retries={'max_attempts': 1}),
        )

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        safe = check_media_write(key, data)
        ct = (content_type or "application/octet-stream").split(";", 1)[0].strip() or "application/octet-stream"
        self._client.put_object(
            Bucket=self._cfg.bucket,
            Key=safe,
            Body=data,
            ContentType=ct,
        )

        return f'/media-files/{safe}'

    def put_png(self, *, key: str, png_bytes: bytes) -> str:
        return self.put_bytes(key=key, data=png_bytes, content_type="image/png")

    def get_bytes(self, *, key: str) -> tuple[bytes, str] | None:
        try:
            obj = self._client.get_object(Bucket=self._cfg.bucket, Key=sanitize_key(key))
        except Exception:
            return None
        stream = obj["Body"]
        try:
            return stream.read(), obj.get("ContentType") or "application/octet-stream"
        finally:
            stream.close()

    def stat(self, *, key: str) -> tuple[int, str] | None:
        try:
            obj = self._client.head_object(Bucket=self._cfg.bucket, Key=sanitize_key(key))
        except Exception:
            return None
        return int(obj.get("ContentLength", 0)), obj.get("ContentType") or "application/octet-stream"

    def get_range(self, *, key: str, start: int, end: int | None) -> tuple[bytes, str, int] | None:
        found_stat = self.stat(key=key)
        if found_stat is None:
            return None
        total, mime = found_stat
        if start >= total:
            return b"", mime, total
        stop = total - 1 if end is None else min(end, total - 1)
        try:
            obj = self._client.get_object(
                Bucket=self._cfg.bucket, Key=sanitize_key(key), Range=f"bytes={start}-{stop}"
            )
        except Exception:
            return None
        stream = obj["Body"]
        try:
            return stream.read(), obj.get("ContentType") or mime, total
        finally:
            stream.close()

    def delete(self, *, key: str) -> None:
        safe = sanitize_key(key)
        self._client.delete_object(Bucket=self._cfg.bucket, Key=safe)


def build_s3_storage_from_settings() -> S3MediaStorage:
    if not settings.s3_bucket or not settings.s3_access_key_id or not settings.s3_secret_access_key:
        raise RuntimeError("S3 storage selected but missing S3_BUCKET/S3_ACCESS_KEY_ID/S3_SECRET_ACCESS_KEY")

    cfg = S3Config(
        endpoint_url=settings.s3_endpoint_url,
        region=settings.s3_region,
        bucket=settings.s3_bucket,
        access_key_id=settings.s3_access_key_id,
        secret_access_key=settings.s3_secret_access_key,
        public_base_url=settings.s3_public_base_url,
    )
    return S3MediaStorage(cfg)
