"""Synthetic Fabric heartbeats and isolated Prism fixtures. No real Minecraft login."""

import json
import os
import time
from zipfile import ZipFile

import pytest

from desktop import discovery, prism
from desktop.profiles import LauncherProfile, load_profile, save_profile


def beacon(home, pid, **changes):
    path = home / f"world-{pid}.json"
    state = dict(
        pid=pid,
        player="Player",
        minecraft="26.1",
        integrated=True,
        world="session",
        port=54321,
        published=True,
        mod="0.1.1",
    )
    path.write_text(json.dumps(state | changes))
    path.chmod(0o600)
    return path


def test_beacon_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    pid = os.getpid()
    assert not discovery.discover_world().port
    beacon(tmp_path, pid, world="")
    assert "单人" in discovery.discover_world().message
    beacon(tmp_path, pid, published=False)
    assert "开放" in discovery.discover_world().message
    path = beacon(tmp_path, pid)
    first = discovery.discover_world()
    assert first.port == 54321 and first.player == "Player"
    beacon(tmp_path, pid, world="another")
    assert discovery.discover_world().identity != first.identity
    beacon(tmp_path, pid, port=44321)
    assert discovery.discover_world().port == 44321
    other = beacon(tmp_path, os.getppid())
    assert not discovery.discover_world().port
    other.unlink()
    past = time.time() - 20
    os.utime(path, (past, past))
    assert not discovery.discover_world().port
    path.write_text("{")
    assert not discovery.discover_world().port


@pytest.mark.parametrize(
    "changes",
    [
        {"port": True},
        {"port": 65536},
        {"port": -1},
        {"published": "true"},
        {"integrated": False},
        {"player": "../a"},
        {"minecraft": "1.21"},
    ],
)
def test_fail_closed(tmp_path, changes):
    world = discovery.read_world(beacon(tmp_path, os.getpid(), **changes))
    assert not world or not world.port


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_private_live_beacon(tmp_path):
    path = beacon(tmp_path, os.getpid())
    path.chmod(0o644)
    assert discovery.read_world(path) is None
    path.unlink()
    path.symlink_to(beacon(tmp_path, 2147483647))
    assert discovery.read_world(path) is None
    assert discovery.read_world(path.resolve()) is None


def test_restore_discovered_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "ROOT", tmp_path)
    server = tmp_path / "runtime/b1/mac/llama-server"
    model = tmp_path / "models/demo.gguf"
    for file in (server, model):
        file.parent.mkdir(parents=True)
        file.touch()
    server.chmod(0o700)
    profile = LauncherProfile()
    discovery.detect_local(profile)
    saved = save_profile(profile, tmp_path / "launcher.json")
    assert load_profile(saved).llama_server_path == str(server)
    assert load_profile(saved).gguf_path == str(model)


def jar(path, version, identifier="minecompanion_client"):
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "fabric.mod.json",
            json.dumps(dict(id=identifier, depends={"minecraft": "~26.1"}, version=version)),
        )
        archive.writestr("com/minecompanion/client/mc/MineCompanionClientMod.class", "fixture")


@pytest.fixture
def instance(tmp_path, monkeypatch):
    monkeypatch.setattr(prism, "INSTANCES", tmp_path)
    monkeypatch.setattr(prism, "LIBS", tmp_path)
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "home"))
    root = tmp_path / prism.TARGET
    mods = root / "minecraft/mods"
    mods.mkdir(parents=True)
    (root / "mmc-pack.json").write_text(
        json.dumps(
            {
                "components": [
                    {"uid": "net.minecraft", "version": "26.1"},
                    {"uid": "net.fabricmc.fabric-loader", "version": "0.20.1"},
                ]
            }
        )
    )
    jar(mods / "minecompanion-client-old.jar", "0.1.0")
    jar(tmp_path / "minecompanion-client-new.jar", "0.1.1")
    return prism.inspect_mod()


def test_update_backup_and_verify(instance, monkeypatch):
    monkeypatch.setattr(prism, "check_idle", lambda: None)
    neighbor = instance.target.with_name("other.jar")
    neighbor.write_bytes(b"unchanged")
    backup = prism.install(instance)
    assert prism.digest(backup) == instance.before
    assert prism.digest(instance.target) == instance.after
    assert neighbor.read_bytes() == b"unchanged"
    assert prism.review()[1] is None


def test_update_rechecks_java_before_replacement(instance, monkeypatch):
    monkeypatch.setattr(prism.sys, "platform", "darwin")
    states = iter(["/bin/ps", "/jre/bin/java"])
    monkeypatch.setattr(prism.subprocess, "check_output", lambda *a, **kw: next(states))
    with pytest.raises(ValueError, match="Java"):
        prism.install(instance)
    assert prism.digest(instance.target) == instance.before
    assert not list(instance.target.parent.glob("*.tmp"))


def test_refuse_unrelated_mod_and_changed_source(instance, monkeypatch):
    monkeypatch.setattr(prism, "check_idle", lambda: None)
    jar(instance.source, "0.1.2")
    with pytest.raises(ValueError, match="变化"):
        prism.install(instance)
    jar(instance.target, "0.1.0", "unrelated")
    with pytest.raises(ValueError, match="身份"):
        prism.inspect_mod()


def test_save_key_is_optional_and_never_becomes_a_path(tmp_path):
    pid = os.getpid()
    path = beacon(tmp_path, pid, saveKey="a" * 64, world="A")
    first = discovery.read_world(path)
    assert first.save_key == "a" * 64
    reopened = discovery.read_world(beacon(tmp_path, pid, saveKey="a" * 64, world="B"))
    assert reopened.save_key == first.save_key and reopened.identity != first.identity
    for invalid in ["../escape", "f" * 63, True, None, {}]:
        older = discovery.read_world(beacon(tmp_path, pid, saveKey=invalid))
        assert older.port == 54321 and not older.save_key
