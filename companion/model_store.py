"""Manage the pinned GGUF. Run blocking operations off the UI and controller threads."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from enum import StrEnum, auto
from functools import partial, wraps
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from .paths import frozen, resource_root, user_paths

CHUNK = 256 * 1024


@dataclass(frozen=True)
class ModelSpec:
    repo: str
    filename: str
    revision: str
    size: int
    sha256: str
    license: str

    def __post_init__(self) -> None:
        if not (
            re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", self.repo)
            and re.fullmatch(r"[\w-][\w.-]*\.gguf", self.filename)
            and re.fullmatch(r"[0-9a-f]{40}", self.revision)
            and re.fullmatch(r"[0-9a-f]{64}", self.sha256)
            and self.size > 0
        ):
            raise ValueError("unsafe")

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{self.filename}"

    @classmethod
    def read(cls) -> ModelSpec:
        manifest = resource_root() / "models/manifest.json"
        return cls(**json.loads(manifest.read_text(encoding="utf-8")))


class State(StrEnum):
    MISSING = auto()
    QUEUED = auto()
    DOWNLOADING = auto()
    PAUSED = auto()
    VERIFYING = auto()
    INSTALLED = auto()
    FAILED = auto()
    CORRUPT = auto()
    INCOMPATIBLE = auto()
    DELETING = auto()


@dataclass(frozen=True)
class Snapshot:
    state: State
    total: int
    completed: int = 0
    speed: float = 0
    eta: int | None = None
    error: str = ""
    managed: bool = False
    can_discard: bool = False


def validate_gguf(path: Path) -> None:
    """Screen obvious mismatches before asking llama-server to load the model."""
    if path.suffix.lower() != ".gguf":
        raise ValueError("incompatible")
    _check_header(path)


def _check_header(path: Path) -> None:
    try:
        if not path.is_file():
            raise ValueError("incompatible")
        with path.open("rb") as source:
            header = source.read(24)
        if len(header) == 24:
            magic, version, tensors, entries = struct.unpack("<4sIQQ", header)
            # v2+ uses uint64 counts. Reject implausible/truncated headers.
            if (
                magic == b"GGUF"
                and version in (2, 3)
                and tensors
                and entries
                and path.stat().st_size > 24 + 24 * tensors + 12 * entries
            ):
                return
        raise ValueError("incompatible")
    except OSError:
        raise ValueError("io") from None


def _regular(path: Path) -> bool:
    """Do not write through symlinks or hard links in user-selected directories."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("unsafe")
    return True


@contextmanager
def _lock(directory: Path) -> Iterator[None]:
    if not directory.is_absolute():
        raise ValueError("unsafe")
    if frozen():
        # Guard both the launcher directory and the real binary if started by a link.
        binary = Path(sys.executable)
        for install in {binary.parent.resolve(), binary.resolve().parent}:
            if sys.platform == "darwin" and install.name == "MacOS":
                install = install.parent.parent
            if directory.resolve().is_relative_to(install):
                raise ValueError("unsafe")
    elif directory.resolve().is_relative_to(resource_root()):
        raise ValueError("unsafe")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / ".minecompanion-model.lock"
    _regular(path)
    with path.open("ab") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("busy") from None
        yield


def _operation(method: Callable | None = None, *, recover_source: bool = False) -> Callable:
    if method is None:
        return partial(_operation, recover_source=recover_source)

    @wraps(method)
    def run(self: ModelStore, *args, **kwargs) -> Snapshot:
        if not self._running.acquire(blocking=False):
            return Snapshot(State.FAILED, self.spec.size, error="busy")
        try:
            with ExitStack() as stack:
                try:
                    stack.enter_context(_lock(self.directory))
                except (OSError, ValueError) as exc:
                    # Only a user-initiated folder change can recover a missing drive
                    # or invalid old path. Never bypass an active process's lock.
                    if not recover_source or str(exc) == "busy":
                        raise
                    return self._switch_directory(*args, **kwargs)
                try:
                    return method(self, *args, **kwargs)
                except InterruptedError:
                    if self._cancel:
                        return self._discard()
                    return self._set(State.PAUSED, self._size())
        except OSError as exc:
            return self._fail("disk" if exc.errno == errno.ENOSPC else "io")
        except (httpx.InvalidURL, ImportError):
            return self._fail("network")
        except ValueError as exc:
            # Never surface signed CDN URLs or proxy credentials in snapshots.
            allowed = {
                "busy",
                "disk",
                "network",
                "response",
                "checksum",
                "incompatible",
                "unmanaged",
                "unsafe",
                "io",
            }
            return self._fail(str(exc) if str(exc) in allowed else "io")
        finally:
            self._stop.clear()
            self._cancel = False
            self._running.release()

    return run


class ModelStore:
    """One worker per store. Pause and cancel only signal the running worker."""

    def __init__(
        self,
        directory: Path | None = None,
        *,
        spec: ModelSpec | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.spec = spec or ModelSpec.read()
        self.directory = (directory or user_paths().models).expanduser()
        self.snapshot = Snapshot(State.MISSING, self.spec.size)
        self._verified: dict | None = None
        self._running = threading.Lock()
        self._stop = threading.Event()
        self._cancel = False
        self._transport = transport
        self.accepted_offset: int | None = None

    @property
    def target(self) -> Path:
        return self.directory / self.spec.filename

    @property
    def partial(self) -> Path:
        # An upgrade can only resume bytes for exactly the same model.
        return self.directory / f".minecompanion-{self.spec.sha256}.part"

    @property
    def _receipt(self) -> Path:
        return self.directory / f".minecompanion-{self.spec.sha256}.json"

    def _size(self) -> int:
        return self.partial.stat().st_size if _regular(self.partial) else 0

    def _set(self, state: State, completed: int = 0, **details) -> Snapshot:
        self.snapshot = Snapshot(state, self.spec.size, completed, **details)
        return self.snapshot

    def pause(self) -> None:
        self._stop.set()

    def cancel(self) -> None:
        self._cancel = True
        self.pause()

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise InterruptedError

    def _identity(self, path: Path) -> dict:
        info = path.lstat()
        return {
            "version": 1,
            "sha256": self.spec.sha256,
            "file_id": info.st_ino,
            "birth": getattr(info, "st_birthtime_ns", None),
            "mtime": info.st_mtime_ns,
            "size": info.st_size,
        }

    def is_verified(self) -> bool:
        """Invalidate the previous result as soon as the file changes or disappears."""
        try:
            return (
                self.snapshot.state == State.INSTALLED
                and _regular(self.target)
                and self._verified == self._identity(self.target)
            )
        except (OSError, ValueError):
            return False

    def _owned(self) -> bool:
        try:
            return (
                _regular(self.target)
                and _regular(self._receipt)
                and self._receipt.stat().st_size < 1024
                and json.loads(self._receipt.read_bytes()) == self._identity(self.target)
            )
        except (ValueError, OSError):
            return False

    def _fail(self, error: str) -> Snapshot:
        state = {"checksum": State.CORRUPT, "incompatible": State.INCOMPATIBLE}.get(
            error, State.FAILED
        )
        try:
            if _regular(self.partial):
                return self._set(state, self._size(), error=error, can_discard=True)
        except (ValueError, OSError):
            pass
        return self._set(state, self.snapshot.completed, error=error, managed=self._owned())

    def _validate(self, path: Path) -> dict:
        before = self._identity(path)
        if path.stat().st_size != self.spec.size:
            raise ValueError("checksum")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while block := stream.read(1024 * 1024):
                self._check_stop()
                digest.update(block)
        if digest.hexdigest() != self.spec.sha256:
            raise ValueError("checksum")
        _check_header(path)
        if before != self._identity(path):
            raise ValueError("unsafe")
        return before

    def import_model(self, path: Path) -> Path:
        """Reference external files in place. Never write a management receipt."""
        validate_gguf(path)
        try:
            if path.name.casefold() == self.spec.filename.casefold():
                self._validate(path)
            return path.resolve(strict=True)
        except OSError:
            raise ValueError("io") from None

    def _interrupted_publish(self) -> bool:
        """Only the two regular names created by _publish may share an inode."""
        final = self.target.lstat()
        if stat.S_ISREG(final.st_mode):
            if final.st_nlink == 1:
                return False
            if os.name != "nt" and final.st_nlink == 2:
                try:
                    pending = self.partial.lstat()
                except FileNotFoundError:
                    pass
                else:
                    if os.path.samestat(final, pending):
                        return True
        raise ValueError("unsafe")

    def _inspect(self) -> Snapshot:
        if self.target.exists(follow_symlinks=False):
            interrupted = self._interrupted_publish()
            self._set(State.VERIFYING, self.spec.size)
            self._verified = self._validate(self.target)
            # POSIX may have stopped between link and unlink. Drop the duplicate
            # name only after hashing and rechecking both inodes under the lock.
            # Never manufacture a deletion receipt for an unclaimed model.
            if interrupted and self._interrupted_publish():
                self.partial.unlink()
            return self._set(State.INSTALLED, self.spec.size, managed=self._owned())
        if _regular(self.partial):
            size = self._size()
            if size > self.spec.size:
                self.partial.unlink()
                raise ValueError("checksum")
            return self._set(State.PAUSED, size)
        return self._set(State.MISSING)

    @_operation
    def scan(self) -> Snapshot:
        return self._inspect()

    verify = scan

    @_operation
    def select(self) -> Snapshot:
        """Recheck identity on selection, without implicitly triggering a download."""
        return self.snapshot if self.is_verified() else self._inspect()

    @_operation
    def remove(self) -> Snapshot:
        if not self._owned():
            raise ValueError("unmanaged")
        self._set(State.DELETING)
        self.target.unlink()
        self._receipt.unlink(missing_ok=True)
        return self._inspect()

    def _discard(self) -> Snapshot:
        if _regular(self.partial):
            self.partial.unlink()
        return self._inspect()

    @_operation
    def discard(self) -> Snapshot:
        return self._discard()

    def _space(self, completed: int) -> None:
        if shutil.disk_usage(self.directory).free < self.spec.size - completed + 1024 * 1024:
            raise ValueError("disk")

    def _publish(self) -> Snapshot:
        self._set(State.VERIFYING, self.spec.size)
        try:
            verified = self._validate(self.partial)
        except ValueError as exc:
            if str(exc) in {"checksum", "incompatible"}:
                self.partial.unlink()
            raise
        self._check_stop()
        if _regular(self.target):
            raise ValueError("unmanaged")
        _regular(self._receipt)
        # Never replace a user's GGUF, even if one appeared while hashing.
        if os.name == "nt":
            self.partial.rename(self.target)
        else:
            os.link(self.partial, self.target)
            self.partial.unlink()
        if self._identity(self.target) != verified:
            raise ValueError("unsafe")
        self._verified = verified
        with NamedTemporaryFile(dir=self.directory, delete_on_close=False) as temp:
            temp.write(json.dumps(verified).encode())
            temp.close()
            Path(temp.name).replace(self._receipt)
        return self._set(State.INSTALLED, self.spec.size, managed=True)

    def _switch_directory(self, destination: Path) -> Snapshot:
        """Leave an unavailable source untouched and adopt only a usable destination."""
        if not destination.expanduser().is_absolute():
            raise ValueError("unsafe")
        new = ModelStore(destination.expanduser().resolve(), spec=self.spec)
        new._stop = self._stop
        with _lock(new.directory):
            result = new._inspect()
            self.directory = new.directory
            self.snapshot = result
            self._verified = new._verified
            return result

    @_operation(recover_source=True)
    def migrate(self, destination: Path) -> Snapshot:
        """Adopt a validated destination or safely copy once, retaining the old data."""
        if not destination.expanduser().is_absolute():
            raise ValueError("unsafe")
        destination = destination.expanduser().resolve()
        if self.directory.resolve() == destination:
            return self._inspect()
        new = ModelStore(destination, spec=self.spec)
        if _regular(self.partial):
            raise ValueError("busy")
        new._stop = self._stop
        with _lock(destination):
            if _regular(new.target) or not _regular(self.target):
                result = new._inspect()
            else:
                if _regular(new.partial):
                    raise ValueError("busy")
                if self.snapshot.state in {State.CORRUPT, State.INCOMPATIBLE}:
                    # An invalid destination from a previous migration must not
                    # prevent a valid source from being copied on the next try.
                    try:
                        self._validate(self.target)
                    except ValueError as exc:
                        if str(exc) not in {"checksum", "incompatible"}:
                            raise
                        self.directory = destination
                        self._verified = None
                        return self._set(State.MISSING)
                result = self._copy_to(new)
            self.directory = destination
            self.snapshot = result
            self._verified = new._verified
            return result

    def _copy_to(self, other: ModelStore) -> Snapshot:
        other._space(0)
        self._set(State.VERIFYING)
        with self.target.open("rb") as source, other.partial.open("xb") as target:
            try:
                while block := source.read(CHUNK):
                    self._check_stop()
                    target.write(block)
                target.flush()
                os.fsync(target.fileno())
            except OSError:
                target.close()
                other.partial.unlink()
                raise
        return other._publish()

    @_operation
    def download(self) -> Snapshot:
        self.accepted_offset = None
        self._set(State.QUEUED)
        if self.target.exists(follow_symlinks=False):
            return self._inspect()
        if self._size() > self.spec.size:
            self.partial.unlink()
            raise ValueError("checksum")
        if self._size() < self.spec.size:
            self._transfer()
        return self._publish()

    def _transfer(self) -> None:
        with httpx.Client(
            headers={"Accept-Encoding": "identity"},
            follow_redirects=True,
            event_hooks={"request": [_trusted_request]},
            timeout=httpx.Timeout(12, connect=8),
            transport=self._transport,
        ) as client:
            failures = 0
            while True:
                self._check_stop()
                offset = self._size()
                if offset == self.spec.size:
                    return
                self._space(offset)
                try:
                    self._request(client, offset)
                except httpx.HTTPError:
                    if failures == 3:
                        raise ValueError("network") from None
                    self._set(State.QUEUED, self._size())
                    self._stop.wait(2**failures)
                    failures += 1

    def _request(self, client: httpx.Client, offset: int) -> None:
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        with client.stream("GET", self.spec.url, headers=headers) as response:
            self._check_stop()
            status = response.status_code
            limit = self.spec.size
            if status == 200:
                # Server ignored Range. Recheck space for a fresh download.
                offset = 0
            elif status == 206:
                content_range = response.headers.get("content-range", "")
                match = re.fullmatch(rf"bytes {offset}-(\d+)/{self.spec.size}", content_range)
                if not match or not offset <= int(match[1]) < self.spec.size:
                    raise ValueError("response")
                limit = int(match[1]) + 1
            elif status == 416 and offset:
                self.partial.unlink()
                raise httpx.ProtocolError("range rejected")
            elif status in (408, 429) or status >= 500:
                response.raise_for_status()
            else:
                raise ValueError("response")
            length = response.headers.get("content-length")
            if length is not None and length != str(limit - offset):
                raise ValueError("response")
            if response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("response")
            if offset and self._size() != offset:
                raise ValueError("unsafe")
            _regular(self.partial)
            # The first accepted response distinguishes resuming a saved partial
            # from silently restarting when a CDN returns a full 200 response.
            if self.accepted_offset is None or offset == 0:
                self.accepted_offset = offset
            start = time.monotonic()
            sample_time, sample_count = start, offset
            speed = 0.0
            count = offset
            self._set(State.DOWNLOADING, count)
            with self.partial.open("ab" if offset else "wb") as target:
                self._space(offset)
                for chunk in response.iter_raw():
                    self._check_stop()
                    if count + len(chunk) > limit:
                        raise ValueError("response")
                    target.write(chunk)
                    count += len(chunk)
                    now = time.monotonic()
                    if now - sample_time >= 0.5:
                        rate = (count - sample_count) / (now - sample_time)
                        speed = (speed + rate) / 2 if speed else rate
                        sample_time, sample_count = now, count
                    eta = (
                        int((self.spec.size - count) / speed)
                        if speed and now - start >= 2
                        else None
                    )
                    self._set(State.DOWNLOADING, count, speed=speed, eta=eta)
                target.flush()
                os.fsync(target.fileno())
            if count != limit:
                raise httpx.ProtocolError("truncated download")


def _trusted_request(request: httpx.Request) -> None:
    url = request.url
    host = url.host
    if not (
        url.scheme == "https"
        and not url.userinfo
        and url.port in (None, 443)
        and (host == "huggingface.co" or host.endswith((".hf.co", ".huggingface.co")))
    ):
        raise ValueError("response")
