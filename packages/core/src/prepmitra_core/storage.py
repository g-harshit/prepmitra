"""File storage behind one interface.

``S3Storage`` talks to Cloudflare R2 (or any S3-compatible store). ``LocalStorage``
keeps files in a folder so the app runs on one machine with no cloud account.
Both hand the browser a signed URL to upload to, so large PDFs never pass
through the API process on R2.
"""

from __future__ import annotations

import hashlib
import hmac
import shutil
import time
from functools import cached_property
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote, urlencode

from .settings import Settings, get_settings


class StorageError(RuntimeError):
    pass


class Storage(Protocol):
    def upload_url(self, key: str, content_type: str) -> str: ...
    def download_url(self, key: str) -> str: ...
    def exists(self, key: str) -> bool: ...
    def size(self, key: str) -> int: ...
    def get_bytes(self, key: str) -> bytes: ...
    def put_bytes(self, key: str, data: bytes, content_type: str) -> None: ...
    def delete_prefix(self, prefix: str) -> None: ...


def _safe_key(key: str) -> str:
    parts = [p for p in key.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts) or key.startswith("/"):
        raise StorageError(f"Unsafe storage key: {key!r}")
    return "/".join(parts)


class LocalStorage:
    """Files in a local folder, with HMAC-signed URLs served by the API."""

    def __init__(self, root: Path, secret: str, expires_seconds: int = 600) -> None:
        self._root = root
        self._secret = secret.encode()
        self._expires = expires_seconds
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self._root / _safe_key(key)

    def sign(self, method: str, key: str, expires_at: int) -> str:
        message = f"{method}\n{_safe_key(key)}\n{expires_at}".encode()
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def verify(self, method: str, key: str, expires_at: int, signature: str) -> bool:
        if expires_at < int(time.time()):
            return False
        return hmac.compare_digest(self.sign(method, key, expires_at), signature)

    def _url(self, method: str, key: str) -> str:
        expires_at = int(time.time()) + self._expires
        query = urlencode({"exp": expires_at, "sig": self.sign(method, key, expires_at)})
        # Relative, so the browser sends it to the same origin as the web app.
        return f"/v1/local-storage/{quote(_safe_key(key))}?{query}"

    def upload_url(self, key: str, content_type: str) -> str:
        return self._url("PUT", key)

    def download_url(self, key: str) -> str:
        return self._url("GET", key)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size

    def get_bytes(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError as exc:
            raise StorageError(f"No stored file at {key!r}") from exc

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def delete_prefix(self, prefix: str) -> None:
        target = self._path(prefix)
        if target.is_dir():
            shutil.rmtree(target)
        elif target.is_file():
            target.unlink()


class S3Storage:
    """Cloudflare R2 through its S3-compatible API."""

    def __init__(
        self,
        bucket: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        expires_seconds: int = 600,
    ) -> None:
        self._bucket = bucket
        self.bucket = bucket
        self._expires = expires_seconds
        self._endpoint_url = endpoint_url
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key

    @cached_property
    def _client(self) -> Any:
        # Made on first use. Loading boto3 and building a client takes over a second
        # of processor time, which a small host turns into many seconds of start-up.
        import boto3
        from botocore.config import Config

        return boto3.client(
            "s3",
            endpoint_url=self._endpoint_url,
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
            region_name="auto",
            config=Config(signature_version="s3v4"),
        )

    def upload_url(self, key: str, content_type: str) -> str:
        return self._client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self._bucket, "Key": _safe_key(key), "ContentType": content_type},
            ExpiresIn=self._expires,
        )

    def download_url(self, key: str) -> str:
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": _safe_key(key)},
            ExpiresIn=self._expires,
        )

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._client.head_object(Bucket=self._bucket, Key=_safe_key(key))
            return True
        except ClientError:
            return False

    def size(self, key: str) -> int:
        head = self._client.head_object(Bucket=self._bucket, Key=_safe_key(key))
        return int(head["ContentLength"])

    def get_bytes(self, key: str) -> bytes:
        from botocore.exceptions import ClientError

        try:
            obj = self._client.get_object(Bucket=self._bucket, Key=_safe_key(key))
        except ClientError as exc:
            raise StorageError(f"No stored file at {key!r}") from exc
        return obj["Body"].read()

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self._bucket, Key=_safe_key(key), Body=data, ContentType=content_type
        )

    def delete_prefix(self, prefix: str) -> None:
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=_safe_key(prefix) + "/"):
            keys = [{"Key": item["Key"]} for item in page.get("Contents", [])]
            if keys:
                self._client.delete_objects(Bucket=self._bucket, Delete={"Objects": keys})


CHECK_KEY = "health/startup-check.txt"


def check_storage(storage: Storage) -> str:
    """Write a small file and read it back. Returns a description for the log.

    Run shortly after the hosted API starts, so wrong storage keys or a wrong
    bucket show up in the log there and not as a user's failed upload.
    """
    if isinstance(storage, S3Storage):
        marker = b"written by the API at start-up"
        try:
            storage.put_bytes(CHECK_KEY, marker, "text/plain")
            found = storage.get_bytes(CHECK_KEY)
        except Exception as exc:  # botocore raises several unrelated types
            raise StorageError(
                f"The storage bucket {storage.bucket!r} could not be used: {exc}"
            ) from exc
        if found != marker:
            raise StorageError(f"The storage bucket {storage.bucket!r} returned different data.")
        return f"bucket {storage.bucket!r}, write and read checked"
    return "a folder on this machine's own disk"


def build_storage(settings: Settings | None = None) -> Storage:
    settings = settings or get_settings()
    if settings.storage_backend == "local":
        return LocalStorage(
            settings.local_storage_path, settings.session_secret, settings.signed_url_seconds
        )
    missing = [
        name
        for name, value in {
            "R2_BUCKET": settings.r2_bucket,
            "R2_ACCESS_KEY_ID": settings.r2_access_key_id,
            "R2_SECRET_ACCESS_KEY": settings.r2_secret_access_key,
        }.items()
        if not value
    ]
    if not settings.s3_endpoint_url and not settings.r2_account_id:
        missing.append("R2_ACCOUNT_ID")
    if missing:
        raise StorageError("STORAGE_BACKEND is 's3' but these are not set: " + ", ".join(missing))
    return S3Storage(
        bucket=settings.r2_bucket,
        endpoint_url=settings.s3_endpoint,
        access_key_id=settings.r2_access_key_id,
        secret_access_key=settings.r2_secret_access_key,
        expires_seconds=settings.signed_url_seconds,
    )


def mock_prefix(user_id: object, mock_id: object) -> str:
    return f"users/{user_id}/mocks/{mock_id}"


def file_key(user_id: object, mock_id: object, kind: str) -> str:
    return f"{mock_prefix(user_id, mock_id)}/{kind}.pdf"
