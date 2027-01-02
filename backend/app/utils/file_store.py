import os
import threading
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel


_locks_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}


def _path_lock(path: Path) -> threading.Lock:
    key = str(path.resolve())
    with _locks_guard:
        if key not in _locks:
            _locks[key] = threading.Lock()
        return _locks[key]


T = TypeVar("T", bound=BaseModel)
R = TypeVar("R", bound=BaseModel)


class JsonCache(Generic[T]):
    """One validated snapshot per store. Never expose mutable cached objects."""

    def __init__(self, schema: type[T], default: Callable[[], T], migrate: Callable[[T], T] | None = None):
        self.schema = schema
        self.default = default
        self.migrate = migrate
        self._signature = None
        self._digest = None
        self._value: T | None = None

    def _snapshot(self, path: Path) -> T:
        with _path_lock(path):
            try:
                info = path.stat()
                signature = (path, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if self._signature == signature and self._value is not None:
                    return self._value
                data = path.read_bytes()
            except FileNotFoundError:
                self._signature = self._digest = self._value = None
                return self.default()

            digest = sha256(data).digest()
            if digest != self._digest or self._value is None:
                parsed = self.schema.model_validate_json(data)
                self._value = self.migrate(parsed) if self.migrate else parsed
                self._digest = digest
            self._signature = signature
            return self._value

    def load(self, path: Path) -> T:
        return self._snapshot(path).model_copy(deep=True)

    def project(self, path: Path, select: Callable[[T], R]) -> R:
        return select(self._snapshot(path)).model_copy(deep=True)


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    with _path_lock(path):
        tmp_path.write_text(content, encoding="utf-8")
        os.replace(tmp_path, path)
