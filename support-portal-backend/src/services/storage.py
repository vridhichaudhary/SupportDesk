import os
import re
import tempfile
import uuid
from abc import ABC, abstractmethod
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from src.core.config import settings
from src.core.exceptions import NotFoundException, ServiceUnavailableException


class BaseStorageProvider(ABC):
    @contextmanager
    def materialize(self, reference):
        """Private temporary parser input; remove it even when parsing fails."""
        content = self.read_file(reference)
        with tempfile.NamedTemporaryFile(suffix=".bin") as file:
            file.write(content)
            file.flush()
            yield file.name

    @abstractmethod
    def upload_file(self, file_content: bytes, filename: str, content_type: str) -> str:
        """Uploads file content and returns public URL string."""
        pass

    @abstractmethod
    def delete_file(self, file_url: str) -> bool:
        """Deletes file by public URL."""
        pass


class LocalStorageProvider(BaseStorageProvider):
    def __init__(
        self, upload_dir: str = "static/uploads/avatars", base_url: str = "/static/uploads/avatars"
    ) -> None:
        self.upload_dir = upload_dir
        self.base_url = base_url
        os.makedirs(self.upload_dir, exist_ok=True)

    def upload_file(self, file_content: bytes, filename: str, content_type: str) -> str:
        ext = os.path.splitext(filename)[1] or ".jpg"
        unique_name = f"{uuid.uuid4()}{ext}"
        filepath = os.path.join(self.upload_dir, unique_name)
        with open(filepath, "wb") as f:
            f.write(file_content)
        return f"{self.base_url}/{unique_name}"

    def delete_file(self, file_url: str) -> bool:
        if not file_url.startswith(self.base_url):
            return False
        filename = file_url.replace(f"{self.base_url}/", "")
        root = Path(self.upload_dir).resolve()
        filepath = (root / filename).resolve()
        if not filename or filename != Path(filename).name or not filepath.is_relative_to(root):
            return False
        if filepath.is_file():
            filepath.unlink()
            return True
        return False

    def read_file(self, reference: str) -> bytes:
        prefix = self.base_url + "/"
        name = reference[len(prefix) :] if reference.startswith(prefix) else ""
        root = Path(self.upload_dir).resolve()
        path = (root / name).resolve()
        if (
            not name
            or name != Path(name).name
            or not path.is_relative_to(root)
            or not path.is_file()
        ):
            raise NotFoundException("Document file not found")
        if path.stat().st_size > 50 * 1024 * 1024:
            raise ServiceUnavailableException("Document exceeds download limit")
        return path.read_bytes()


class SupabaseDocumentStorageProvider(BaseStorageProvider):
    """Private object references; the backend authorizes every download."""

    def __init__(self, url, secret, bucket):
        parsed = urlsplit(url or "")
        if (
            parsed.scheme != "https"
            or not (parsed.hostname or "").endswith(".supabase.co")
            or parsed.username
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
            or not secret
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", bucket)
        ):
            raise ValueError("Private document storage configuration is invalid")
        self.url = url.rstrip("/")
        self.secret = secret
        self.bucket = bucket
        self.prefix = f"supabase://{bucket}/"

    def _name(self, reference):
        name = reference[len(self.prefix) :] if reference.startswith(self.prefix) else ""
        if not re.fullmatch(r"[a-f0-9-]{36}\.[a-z0-9]{1,10}", name):
            raise NotFoundException("Document file not found")
        try:
            uuid.UUID(name.split(".")[0])
        except ValueError:
            raise NotFoundException("Document file not found") from None
        return name

    def _request(self, method, path, **kwargs):
        try:
            response = httpx.request(
                method,
                self.url + "/storage/v1/" + path,
                headers={"apikey": self.secret, **kwargs.pop("headers", {})},
                timeout=20,
                follow_redirects=False,
                **kwargs,
            )
            if response.status_code == 404:
                raise NotFoundException("Document file not found")
            if not 200 <= response.status_code < 300:
                raise ServiceUnavailableException("Private document storage is unavailable")
            return response
        except httpx.HTTPError:
            raise ServiceUnavailableException("Private document storage is unavailable") from None

    def upload_file(self, file_content, filename, content_type):
        bucket = self._request("GET", f"bucket/{self.bucket}")
        try:
            private = bucket.json().get("public") is False
        except ValueError:
            private = False
        if not private:
            raise ServiceUnavailableException("Document storage must use a private bucket")
        if len(file_content) > 50 * 1024 * 1024:
            raise ServiceUnavailableException("Document exceeds upload limit")
        ext = Path(filename).suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,10}", ext):
            ext = ".bin"
        name = f"{uuid.uuid4()}{ext}"
        self._request(
            "POST",
            f"object/{self.bucket}/{name}",
            content=file_content,
            headers={"Content-Type": content_type, "x-upsert": "false"},
        )
        return self.prefix + name

    def read_file(self, reference):
        name = self._name(reference)
        response = self._request("GET", f"object/authenticated/{self.bucket}/{name}")
        if len(response.content) > 50 * 1024 * 1024:
            raise ServiceUnavailableException("Document exceeds download limit")
        return response.content

    def delete_file(self, reference):
        name = self._name(reference)
        self._request("DELETE", f"object/{self.bucket}", json={"prefixes": [name]})
        return True


class CloudinaryStorageProvider(BaseStorageProvider):
    """Stub for Cloudinary CDN Integration."""

    def upload_file(self, file_content: bytes, filename: str, content_type: str) -> str:
        # In production: return cloudinary.uploader.upload(...)['secure_url']
        ext = os.path.splitext(filename)[1] or ".jpg"
        return f"https://res.cloudinary.com/demo/image/upload/v123456789/{uuid.uuid4()}{ext}"

    def delete_file(self, file_url: str) -> bool:
        return True


# Default storage service instance using LocalStorageProvider
storage_provider: BaseStorageProvider = LocalStorageProvider()
document_storage_provider: BaseStorageProvider = LocalStorageProvider(
    upload_dir="static/uploads/documents", base_url="/static/uploads/documents"
)
if settings.DOCUMENT_STORAGE_PROVIDER == "supabase":
    document_storage_provider = SupabaseDocumentStorageProvider(
        settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY, settings.SUPABASE_STORAGE_BUCKET
    )
