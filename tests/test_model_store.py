"""Small synthetic GGUF and MockTransport tests. Real downloads are run separately."""

import hashlib
import os
import struct
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from companion import model_store
from companion.model_store import ModelSpec, ModelStore, State

DATA = struct.pack("<4sIQQ", b"GGUF", 3, 3, 10) + b"test-only" * 128
SPEC = replace(ModelSpec.read(), size=len(DATA), sha256=hashlib.sha256(DATA).hexdigest())


def reply(body=DATA, status=200, **headers):
    return httpx.Response(status, stream=httpx.ByteStream(body), headers=headers)


def store(folder, handler=None, spec=SPEC):
    def unexpected(request):
        pytest.fail(f"unexpected request to {request.url.host}")

    return ModelStore(folder, spec=spec, transport=httpx.MockTransport(handler or unexpected))


def test_missing_does_not_download_and_restart_verifies(tmp_path):
    target_dir = tmp_path / "中文 路径" / "models"
    m = store(target_dir, lambda r: reply())
    assert m.scan().state == State.MISSING
    assert not m.is_verified()
    assert m.download().state == State.INSTALLED
    assert m.is_verified() and m.snapshot.managed
    second = store(target_dir)
    assert second.download().state == State.INSTALLED
    assert second.is_verified()
    assert second.remove().state == State.MISSING
    assert not m.is_verified()


def test_external_replacement_never_becomes_owned(tmp_path):
    m = store(tmp_path, lambda r: reply())
    assert m.download().managed
    replacement = tmp_path / "replacement"
    replacement.write_bytes(DATA)
    replacement.replace(m.target)
    assert not m.is_verified()
    assert m.scan().state == State.INSTALLED
    assert not m.snapshot.managed
    assert m.remove().error == "unmanaged"
    assert m.target.read_bytes() == DATA
    m.target.write_bytes(DATA[1:])
    assert not m.is_verified() and m.verify().state == State.CORRUPT
    assert m.download().error == "checksum"
    assert m.target.read_bytes() == DATA[1:]


def test_import_legacy_without_copy_or_deletion(tmp_path):
    m = store(tmp_path / "managed")
    legacy = tmp_path / m.spec.filename
    legacy.write_bytes(DATA)
    assert m.import_model(legacy) == legacy.resolve()
    assert not m.target.exists()
    assert m.remove().error == "unmanaged"
    legacy.write_bytes(DATA[:-1])
    with pytest.raises(ValueError, match="checksum"):
        m.import_model(legacy)
    assert legacy.is_file()


@pytest.mark.parametrize(
    "name,content",
    [
        ("wrong.txt", DATA),
        ("bad.gguf", b"GGUF"),
        ("bad.gguf", b"x" * 4096),
        ("v1.gguf", DATA.replace(b"\x03", b"\x01", 1)),
        ("flat.gguf", struct.pack("<4sIQQ", b"GGUF", 3, 0, 0) + b"x" * 1024),
    ],
)
def test_incompatible_import(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(ValueError, match="incompatible"):
        store(tmp_path).import_model(path)


def test_custom_import_only_checks_format(tmp_path):
    file = tmp_path / "自定义 Model.GGUF"
    file.write_bytes(DATA[:-1])
    assert store(tmp_path).import_model(file) == file.resolve()


@pytest.mark.parametrize("ignore_range", [False, True])
def test_reopen_resume_or_restart_on_200(tmp_path, ignore_range):
    def server(request):
        assert request.headers["range"] == "bytes=5-"
        assert request.headers["accept-encoding"] == "identity"
        if ignore_range:
            return reply()
        return reply(DATA[5:], 206, **{"content-range": f"bytes 5-{len(DATA) - 1}/{len(DATA)}"})

    store(tmp_path).partial.write_bytes(DATA[:5])
    m = store(tmp_path, server)
    assert m.scan().state == State.PAUSED
    assert m.snapshot.completed == 5
    assert m.download().state == State.INSTALLED
    assert m.accepted_offset == (0 if ignore_range else 5)
    assert m.target.read_bytes() == DATA and not m.partial.exists()


def test_cdn_short_ranges(tmp_path):
    def handler(request):
        offset = int(request.headers["range"][6:-1])
        end = min(len(DATA), offset + 256)
        return reply(
            DATA[offset:end], 206, **{"content-range": f"bytes {offset}-{end - 1}/{len(DATA)}"}
        )

    m = store(tmp_path, handler)
    m.partial.write_bytes(DATA[:7])
    assert m.download().state == State.INSTALLED
    assert m.target.read_bytes() == DATA


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"content-range": f"bytes 0-{len(DATA) - 1}/{len(DATA)}"},
        {"content-range": f"bytes 1-{len(DATA) - 1}/{len(DATA) + 1}"},
        {"content-range": f"bytes 1-{len(DATA) - 1}/{len(DATA)}", "content-length": "7"},
        {"content-range": f"bytes 1-{len(DATA) - 1}/{len(DATA)}", "content-encoding": "gzip"},
    ],
)
def test_do_not_append_mismatched_range(tmp_path, headers):
    m = store(tmp_path, lambda r: reply(DATA[1:], 206, **headers))
    m.partial.write_bytes(DATA[:1])
    assert m.download().error == "response"
    assert not m.target.exists() and m.partial.read_bytes() == DATA[:1]


def test_revision_digest_changes_do_not_mix_bytes(tmp_path):
    old = store(tmp_path)
    old.partial.write_bytes(DATA[:18])
    new = store(tmp_path, lambda req: reply(), replace(SPEC, revision="c" * 40, sha256="e" * 64))
    assert old.partial != new.partial and new.scan().state == State.MISSING
    assert new.download().state == State.CORRUPT
    assert not new.target.exists() and not new.partial.exists()
    assert old.partial.read_bytes() == DATA[:18]


def test_corrupt_and_oversize_retry(tmp_path):
    m = store(tmp_path, lambda r: reply())
    m.partial.write_bytes(DATA + b"x")
    assert m.download().state == State.CORRUPT
    m.partial.write_bytes(DATA[:-1] + b"x")
    assert m.download().error == "checksum"
    assert not m.target.exists()
    assert m.download().state == State.INSTALLED


def test_sha_ok_header_invalid(tmp_path):
    bad = b"x" * len(DATA)
    m = store(tmp_path, lambda r: reply(bad), replace(SPEC, sha256=hashlib.sha256(bad).hexdigest()))
    assert m.download().state == State.INCOMPATIBLE
    assert not m.target.exists()


def test_progress_pause_and_cancel_under_lock(tmp_path, monkeypatch):
    ticks = iter([1, 2, 4])
    monkeypatch.setattr(model_store, "time", SimpleNamespace(monotonic=lambda: next(ticks)))

    def stream():
        yield DATA[:250]
        assert m.snapshot.state == State.DOWNLOADING
        assert m.snapshot.speed == 250 and m.snapshot.eta is None
        yield DATA[250:750]
        assert m.snapshot.completed == 750 and m.snapshot.eta is not None
        m.pause()
        yield DATA[750:]

    m = store(tmp_path, lambda r: httpx.Response(200, stream=Chunks(stream)))
    assert m.download().state == State.PAUSED
    assert m.partial.read_bytes() == DATA[:750]
    assert m.discard().state == State.MISSING
    assert not m.partial.exists()


class Chunks(httpx.SyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks

    def __iter__(self):
        yield from self.chunks()


def test_cancel_removes_only_partial(tmp_path):
    def stream():
        yield DATA[:250]
        m.cancel()
        yield DATA[250:]

    m = store(tmp_path, lambda r: httpx.Response(200, stream=Chunks(stream)))
    unrelated = tmp_path / "private.gguf"
    unrelated.write_bytes(DATA)
    assert m.download().state == State.MISSING
    assert not m.partial.exists() and not m.target.exists()
    assert unrelated.read_bytes() == DATA


def test_network_retry_interrupt_503_416(tmp_path, monkeypatch):
    attempts = []

    def stream():
        yield DATA[:2]
        raise httpx.ReadError("interrupted")

    def handler(request):
        attempts.append(request.headers.get("range"))
        match len(attempts):
            case 1:
                return httpx.Response(200, stream=Chunks(stream))
            case 2:
                return reply(b"", 503)
            case 3:
                return reply(b"", 416)
            case _:
                return reply()

    m = store(tmp_path, handler)
    monkeypatch.setattr(m._stop, "wait", lambda duration: None)
    assert m.download().state == State.INSTALLED
    assert attempts == [None, "bytes=2-", "bytes=2-", None]


def test_network_fails_bounded_with_partial(tmp_path, monkeypatch):
    delays = []
    m = store(tmp_path, lambda r: reply(b"", 503))
    m.partial.write_bytes(DATA[:10])
    monkeypatch.setattr(m._stop, "wait", delays.append)
    assert m.download().error == "network"
    assert m.partial.read_bytes() == DATA[:10]
    assert delays == [1, 2, 4]


@pytest.mark.parametrize(
    "redirect,expected",
    [
        ("https://us.aws.cdn.hf.co/test", State.INSTALLED),
        ("http://huggingface.co/test", State.FAILED),
        ("https://evil-hf.co/test", State.FAILED),
        ("https://hf.co.example.org/test", State.FAILED),
        ("https://user@cdn.hf.co/test", State.FAILED),
    ],
)
def test_redirect_allowlist(tmp_path, redirect, expected):
    def handler(request):
        if str(request.url) == SPEC.url:
            return reply(b"", 302, location=redirect)
        assert expected == State.INSTALLED
        return reply()

    assert store(tmp_path, handler).download().state == expected


def test_insufficient_space_before_network(tmp_path, monkeypatch):
    monkeypatch.setattr(model_store.shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    m = store(tmp_path)
    assert m.download().error == "disk"
    assert not m.partial.exists()


def test_concurrent_process_exclusion(tmp_path):
    m = store(tmp_path)
    with model_store._lock(m.directory):
        assert m.download().error == "busy"
        command = (
            "import sys; from pathlib import Path; from companion.model_store import ModelStore;"
            "assert ModelStore(Path(sys.argv[1])).scan().error == 'busy'"
        )
        subprocess.run(
            [sys.executable, "-c", command, str(tmp_path)],
            check=True,
            cwd=model_store.resource_root(),
            timeout=15,
        )
    assert m.scan().state == State.MISSING


def test_migration_retains_rollback_and_external_files(tmp_path):
    m = store(tmp_path / "old", lambda r: reply())
    assert m.download().state == State.INSTALLED
    original = m.target
    destination = tmp_path / "已迁移"
    assert m.migrate(destination).managed
    assert m.directory == destination.resolve()
    assert m.is_verified() and m.target.read_bytes() == original.read_bytes()
    assert m.remove().state == State.MISSING
    assert original.read_bytes() == DATA
    existing = tmp_path / "existing"
    existing.mkdir()
    external = existing / m.spec.filename
    external.write_bytes(DATA)
    assert m.migrate(existing).state == State.INSTALLED
    assert m.is_verified() and not m.snapshot.managed
    assert m.remove().error == "unmanaged"
    assert external.is_file()


def test_migration_conflict_rollback(tmp_path):
    m = store(tmp_path / "old", lambda r: reply())
    assert m.download().state == State.INSTALLED
    original = m.directory
    destination = tmp_path / "used"
    destination.mkdir()
    external = destination / m.spec.filename
    external.write_bytes(b"private")
    assert m.migrate(destination).error == "checksum"
    assert m.directory == original and m.target.read_bytes() == DATA
    assert external.read_bytes() == b"private"


def test_migration_from_missing_and_paused(tmp_path):
    m = store(tmp_path / "new")
    assert m.migrate(tmp_path / "moved").state == State.MISSING
    m.partial.write_bytes(DATA[:20])
    assert m.migrate(tmp_path / "again").error == "busy"
    assert m.partial.read_bytes() == DATA[:20]


@pytest.mark.skipif(os.name == "nt", reason="symlink privilege may be unavailable")
def test_symlink_does_not_clobber(tmp_path):
    m = store(tmp_path)
    victim = tmp_path / "do-not-write"
    victim.write_bytes(b"private")
    m.partial.symlink_to(victim)
    assert m.download().error == "unsafe"
    assert m.discard().error == "unsafe"
    assert victim.read_bytes() == b"private"


def test_protect_source_and_packaged_dirs(tmp_path, monkeypatch):
    assert store(model_store.resource_root() / "models").scan().error == "unsafe"
    monkeypatch.setattr(model_store, "frozen", lambda: True)
    assert store(Path(sys.executable).parent / "models").scan().error == "unsafe"
    assert store(Path("relative")).scan().error == "unsafe"


def test_migration_retries_after_invalid_destination(tmp_path):
    m = store(tmp_path / "old", lambda r: reply())
    assert m.download().state == State.INSTALLED
    wrong = tmp_path / "wrong"
    wrong.mkdir()
    (wrong / m.spec.filename).write_bytes(b"private")
    assert m.migrate(wrong).state == State.CORRUPT
    assert m.migrate(tmp_path / "another").state == State.INSTALLED
    assert m.is_verified() and m.target.read_bytes() == DATA
    m.target.write_bytes(b"damaged")
    assert m.scan().state == State.CORRUPT
    assert m.migrate(tmp_path / "elsewhere").state == State.MISSING
    assert (tmp_path / "another" / m.spec.filename).read_bytes() == b"damaged"


def test_failed_transfer_snapshot_hides_proxy_details(tmp_path):
    def handler(request):
        raise ValueError("secret proxy credentials")

    m = store(tmp_path, handler)
    assert m.download().error == "io"
    assert "secret" not in repr(m.snapshot)


@pytest.mark.parametrize(
    "overrides",
    [
        {"repo": "../repo"},
        {"filename": "../../f.gguf"},
        {"revision": "main"},
        {"sha256": "bad"},
        {"size": -1},
    ],
)
def test_pin_and_location_validation(overrides):
    with pytest.raises(ValueError, match="unsafe"):
        replace(SPEC, **overrides)


def test_select_rechecks_file_and_never_initiates_transfer(tmp_path):
    m = store(tmp_path)
    m.target.write_bytes(DATA)
    assert m.scan().state == State.INSTALLED
    assert m.select().state == State.INSTALLED
    m.target.write_bytes(DATA[:-1])
    assert m.select().state == State.CORRUPT
    m.target.unlink()
    assert m.select().state == State.MISSING


def test_failed_resume_reports_and_guards_partial(tmp_path):
    m = store(tmp_path, lambda request: reply(b"", 404))
    m.partial.write_bytes(DATA[:11])
    assert m.download().error == "response"
    assert m.snapshot.can_discard and m.snapshot.completed == 11
    with model_store._lock(tmp_path):
        assert m.discard().error == "busy"
        assert m.partial.read_bytes() == DATA[:11]
    assert m.discard().state == State.MISSING
    assert not m.snapshot.can_discard and not m.partial.exists()


def test_unavailable_source_can_switch_only_to_valid_directory(tmp_path):
    old = tmp_path / "unavailable"
    old.write_bytes(b"unrelated")
    m = store(old / "models")
    assert m.scan().error == "io"
    new = store(tmp_path / "other")
    new.directory.mkdir()
    new.target.write_bytes(b"private")
    assert m.migrate(new.directory).state == State.CORRUPT
    assert m.directory == old / "models"
    assert new.target.read_bytes() == b"private"
    new.target.write_bytes(DATA)
    with model_store._lock(new.directory):
        assert m.migrate(new.directory).error == "busy"
        assert m.directory == old / "models"
    assert m.migrate(new.directory).state == State.INSTALLED
    assert m.directory == new.directory.resolve() and m.is_verified()
    assert not m.snapshot.managed and old.read_bytes() == b"unrelated"
    with model_store._lock(new.directory):
        assert m.migrate(tmp_path / "third").error == "busy"
        assert m.directory == new.directory.resolve()


@pytest.mark.skipif(os.name == "nt", reason="only POSIX publishing uses link + unlink")
@pytest.mark.parametrize("method", ["scan", "download"])
def test_interrupted_link_publication_recovers_without_network(tmp_path, method):
    m = store(tmp_path)
    m.partial.write_bytes(DATA)
    os.link(m.partial, m.target)
    assert getattr(m, method)().state == State.INSTALLED
    assert m.is_verified() and not m.partial.exists()
    assert m.remove().error == "unmanaged"
    assert m.target.read_bytes() == DATA


@pytest.mark.skipif(os.name == "nt", reason="only POSIX publishing uses link + unlink")
def test_reject_linked_external_or_corrupt_target_without_unlink(tmp_path):
    m = store(tmp_path)
    other = tmp_path / "external.gguf"
    other.write_bytes(DATA)
    os.link(other, m.target)
    assert m.scan().error == "unsafe"
    assert m.target.read_bytes() == other.read_bytes() == DATA
    os.link(other, m.partial)
    assert m.download().error == "unsafe"
    assert other.read_bytes() == DATA
    other.unlink()
    m.target.write_bytes(b"damaged")
    assert m.scan().state == State.CORRUPT
    assert m.target.exists() and m.partial.exists()
