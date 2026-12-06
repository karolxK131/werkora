"""Magazyn plików dokumentów (etap 5, E5-01; decyzja H-1).

Dwa adaptery z tym samym interfejsem:

* ``LocalStorage`` – katalog na dysku (instalacja na Windows, programista; ``DOCUMENTS_DIR``),
* ``S3Storage`` – magazyn zgodny z S3 (produkcja; w dev i CI MinIO; ``S3_*``).

Zasady wspólne:

* plik zapisany pod kluczem jest **niezmienny** – ponowny zapis pod tym samym kluczem innej treści jest
  błędem (archiwum ofert nie może zostać podmienione),
* klucz budowany przez aplikację (UUID firmy / rodzaj / UUID dokumentu) – bez nazw klientów i danych osobowych,
* pliki trafiają do przeglądarki wyłącznie przez backend (kontrola firmy i roli) – bucket jest prywatny.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path

from .config import settings

KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*$")


class StorageError(RuntimeError):
    pass


def check_key(key: str) -> str:
    if not KEY_RE.match(key) or ".." in key:
        raise StorageError(f"Niedozwolony klucz pliku: {key!r}")
    return key


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class LocalStorage:
    name = "local"

    def __init__(self, root: Path):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / check_key(key)

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        if path.exists():
            if sha256_bytes(path.read_bytes()) == sha256_bytes(data):
                return  # ten sam plik – zapis idempotentny
            raise StorageError(f"Plik {key} już istnieje i ma inną treść – dokumentów nie nadpisujemy")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)  # atomowo: nikt nie zobaczy połowy pliku
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise StorageError(f"Brak pliku {key} w magazynie dokumentów")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        """Tylko usuwanie firmy i retencja (E7-04c/e) – zwykła praca aplikacji nigdy nie usuwa dokumentów."""
        self._path(key).unlink(missing_ok=True)

    def ping(self) -> bool:
        """Katalog istnieje (lub da się go utworzyć) i można w nim pisać."""
        self.root.mkdir(parents=True, exist_ok=True)
        return os.access(self.root, os.W_OK)

    def keys(self, prefix: str = "") -> list[str]:
        if not self.root.exists():
            return []
        out = []
        for p in self.root.rglob("*"):
            if p.is_file() and not p.name.startswith(".tmp-"):
                k = p.relative_to(self.root).as_posix()
                if k.startswith(prefix):
                    out.append(k)
        return sorted(out)


class S3Storage:
    name = "s3"

    def __init__(self, bucket: str, endpoint_url: str | None = None, region: str = "eu-central-1",
                 prefix: str = "", client=None, access_key: str | None = None, secret_key: str | None = None):
        if client is None:
            import boto3  # import tylko przy użyciu S3 – instalacja lokalna go nie potrzebuje
            from botocore.config import Config

            client = boto3.client(
                "s3", endpoint_url=endpoint_url, region_name=region,
                aws_access_key_id=access_key or os.environ.get("S3_ACCESS_KEY_ID") or None,
                aws_secret_access_key=secret_key or os.environ.get("S3_SECRET_ACCESS_KEY") or None,
                config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3, "mode": "standard"}))
        self.client = client
        self.bucket = bucket
        self.prefix = f"{prefix}/" if prefix else ""

    def _key(self, key: str) -> str:
        return self.prefix + check_key(key)

    def _missing(self, e: Exception) -> bool:
        code = str(getattr(e, "response", {}).get("Error", {}).get("Code", ""))
        return code in ("404", "NoSuchKey", "NotFound")

    def put(self, key: str, data: bytes) -> None:
        if self.exists(key):
            if sha256_bytes(self.get(key)) == sha256_bytes(data):
                return
            raise StorageError(f"Plik {key} już istnieje i ma inną treść – dokumentów nie nadpisujemy")
        import base64

        md5 = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
        # ContentMD5: magazyn odrzuci plik uszkodzony w drodze
        self.client.put_object(Bucket=self.bucket, Key=self._key(key), Body=data, ContentMD5=md5,
                               ContentType="application/octet-stream")

    def get(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=self._key(key))["Body"].read()
        except Exception as e:  # botocore.exceptions.ClientError
            if self._missing(e):
                raise StorageError(f"Brak pliku {key} w magazynie dokumentów") from e
            raise

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except Exception as e:
            if self._missing(e):
                return False
            raise

    def ping(self) -> bool:
        self.client.head_bucket(Bucket=self.bucket)
        return True

    def delete(self, key: str) -> None:
        """Tylko usuwanie firmy i retencja (E7-04c/e). Przy włączonym wersjonowaniu/blokadzie w magazynie
        poprzednie wersje wygasają zgodnie z jego zasadami retencji."""
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))

    def keys(self, prefix: str = "") -> list[str]:
        out, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": self.prefix + prefix}
            if token:
                kw["ContinuationToken"] = token
            r = self.client.list_objects_v2(**kw)
            out += [o["Key"][len(self.prefix):] for o in r.get("Contents", [])]
            if not r.get("IsTruncated"):
                return sorted(out)
            token = r.get("NextContinuationToken")


@lru_cache(maxsize=1)
def get_storage():
    if settings.storage_backend == "s3":
        return S3Storage(settings.s3_bucket, settings.s3_endpoint_url, settings.s3_region, settings.s3_prefix)
    return LocalStorage(settings.documents_dir)
