"""Synthetic launcher metadata and JARs, isolated from real games, accounts and worlds."""

import json
import os
from time import monotonic
from zipfile import ZipFile

import pytest

from companion.paths import user_paths
from desktop import prism


def jar(path, identifier, version):
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "fabric.mod.json",
            json.dumps({"id": identifier, "version": version, "depends": {"minecraft": "~26.1"}}),
        )
        if identifier == prism.MOD:
            archive.writestr("com/minecompanion/client/mc/MineCompanionClientMod.class", "mock")


def pack(root, mc="26.1", loader="0.20.1"):
    (root / "mmc-pack.json").write_text(
        json.dumps(
            {
                "components": [
                    {"uid": "net.minecraft", "version": mc},
                    {"uid": "net.fabricmc.fabric-loader", "version": loader},
                ]
            }
        )
    )


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path / "home"))
    paths = user_paths(system="darwin", home=tmp_path)
    monkeypatch.setattr(prism, "user_paths", lambda: paths)
    monkeypatch.setattr(prism, "INSTANCES", paths.prism / "instances")
    monkeypatch.setattr(prism, "LIBS", tmp_path / "App Bundle" / "libs")
    monkeypatch.setattr(prism, "resource_root", lambda: prism.LIBS.parent)
    monkeypatch.setattr(prism, "frozen", lambda: True)
    monkeypatch.setattr(prism, "check_idle", lambda: None)
    prism.LIBS.mkdir(parents=True)
    jar(prism.LIBS / "minecompanion-client-0.1.14.jar", prism.MOD, "0.1.14")
    jar(prism.LIBS / f"fabric-api-{prism.API_VERSION}.jar", prism.API, prism.API_VERSION)
    components = [
        {
            "name": prism.API if path.name.startswith("fabric") else prism.MOD,
            "hashes": [{"alg": "SHA-256", "content": prism.digest(path)}],
        }
        for path in prism.LIBS.glob("*.jar")
    ]
    (prism.resource_root() / "sbom.json").write_text(json.dumps({"components": components}))
    root = prism.INSTANCES / "测试 玩家"
    (root / "minecraft").mkdir(parents=True)
    pack(root)
    return root


def test_launcher_discovery_is_read_only(game):
    paths = prism.user_paths()
    profile = paths.prism.parent / "ModrinthApp/profiles/中文"
    profile.mkdir(parents=True)
    (profile / "profile.json").write_text(
        json.dumps({"game_version": "26.1", "loader": "fabric", "loader_version": "0.20.1"})
    )
    official = paths.minecraft / "versions/fabric"
    official.mkdir(parents=True)
    (official / "fabric.json").write_text(
        json.dumps(
            {"inheritsFrom": "26.1", "libraries": [{"name": "net.fabricmc:fabric-loader:0.20.1"}]}
        )
    )
    assert {row.root for row in prism.inventory()} == {game, profile, paths.minecraft}
    for selected in [profile, paths.minecraft, game / "minecraft"]:
        plan = prism.inspect_mod(selected)
        assert plan.target.parent == selected / "mods"
        assert not plan.target.parent.exists()


def test_install_verify_update_both_and_preserve_neighbor(game):
    plan = prism.inspect_mod(game)
    assert len(plan.changes) == 2
    assert prism.install(plan) is None
    assert not prism.inspect_mod(game).changes
    other = plan.target.with_name("other.jar")
    jar(other, "other", "1.2.3")
    neighbor = other.read_bytes()
    jar(plan.target, prism.MOD, "0.1.0")
    jar(plan.api.target, prism.API, "0.120.0+1.21.5")
    update = prism.inspect_mod(game)
    backup = prism.install(update)
    assert {prism.digest(path) for path in backup.parent.iterdir()} == {
        update.before,
        update.api.before,
    }
    assert not prism.inspect_mod(game).changes
    assert other.read_bytes() == neighbor
    assert not list(plan.target.parent.glob("*.tmp"))


@pytest.mark.parametrize("previous", [True, False])
def test_second_jar_failure_rolls_back_first(game, previous, monkeypatch):
    plan = prism.inspect_mod(game)
    if previous:
        plan.target.parent.mkdir()
        jar(plan.target, prism.MOD, "0.1.0")
        jar(plan.api.target, prism.API, "0.110.0+1.21")
        plan = prism.inspect_mod(game)
    operation = "replace" if previous else "link"
    real = getattr(os, operation)

    def fail_second(source, target):
        if target == plan.api.target:
            assert prism.digest(plan.target) == plan.after
            raise PermissionError("mock file in use")
        real(source, target)

    monkeypatch.setattr(os, operation, fail_second)
    with pytest.raises(PermissionError):
        prism.install(plan)
    assert not list(plan.target.parent.glob("*.tmp"))
    assert prism.inspect_mod(game) == plan


@pytest.mark.parametrize("previous", [True, False])
def test_rollback_preserves_concurrent_in_place_edit(game, previous, monkeypatch):
    plan = prism.inspect_mod(game)
    if previous:
        plan.target.parent.mkdir()
        jar(plan.target, prism.MOD, "0.1.0")
        original = plan.target.read_bytes()
        plan = prism.inspect_mod(game)
    real_link = os.link

    def fail_after_edit(source, target):
        if target == plan.api.target:
            assert prism.digest(plan.target) == plan.after
            plan.target.write_bytes(b"concurrent launcher edit")
            raise PermissionError("mock file in use")
        real_link(source, target)

    monkeypatch.setattr(prism.os, "link", fail_after_edit)
    with pytest.raises(ValueError, match="自动恢复失败"):
        prism.install(plan)
    assert plan.target.read_bytes() == b"concurrent launcher edit"
    assert not plan.api.target.exists()
    assert not list(plan.target.parent.glob("*.tmp"))
    if previous:
        backups = prism.user_paths().data / "backups"
        assert [p.read_bytes() for p in backups.glob("mods-*/*.jar")] == [original]


@pytest.mark.parametrize("mc,loader", [("1.21", "0.20.1"), ("26.1", "0.18.3"), ("26.1", "")])
def test_changed_loader_or_game_rejected_before_install(game, mc, loader):
    plan = prism.inspect_mod(game)
    pack(game, mc, loader)
    with pytest.raises(ValueError, match="Fabric Loader"):
        prism.install(plan)
    assert not plan.target.parent.exists()


def test_refuse_renamed_duplicates_and_downgrade(game):
    plan = prism.inspect_mod(game)
    prism.install(plan)
    other = plan.target.with_name("old.jar")
    jar(other, prism.API, "0.110.0+1.21")
    with pytest.raises(ValueError, match="重复"):
        prism.inspect_mod(game)
    other.unlink()
    jar(plan.api.target, prism.API, "1.0.0+26.1")
    with pytest.raises(ValueError, match="降级"):
        prism.inspect_mod(game)


def test_refuse_corrupt_bundled_api(game):
    source = prism.inspect_mod(game).api.source
    with source.open("ab") as file:
        file.write(b"corruption")
    with pytest.raises(ValueError, match="校验失败"):
        prism.inspect_mod(game)
    assert not (game / "minecraft/mods").exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows may restrict symlink creation")
def test_refuse_redirected_mods(game, tmp_path):
    mods = game / "minecraft/mods"
    mods.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="mods"):
        prism.inspect_mod(game)


def test_windows_java_check_fails_closed(monkeypatch):
    monkeypatch.setattr(prism.sys, "platform", "win32")
    for names in ([], ["javaw.EXE", "other.exe"], ["Java.exe"]):
        monkeypatch.setattr(prism, "_windows_processes", lambda: names)
        with pytest.raises(ValueError, match="Java"):
            prism.check_idle()
    monkeypatch.setattr(prism, "_windows_processes", lambda: ["Explorer.exe"])
    prism.check_idle()


def test_gui_selection_and_cancel(game, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtTest import QTest

    from companion.controller import ApplicationController
    from desktop.app import Window

    app = qt.QApplication.instance() or qt.QApplication([])
    window = Window(ApplicationController())

    def wait_until(predicate):
        end = monotonic() + 5
        while not predicate() and monotonic() < end:
            app.processEvents()
            QTest.qWait(20)
        assert predicate()

    try:
        window.show()
        window._navigate(4)
        wait_until(lambda: not window.update_job and not window.inventory_job)
        assert window.instances.topLevelItemCount() == 1
        window.instances.itemClicked.emit(window.instances.topLevelItem(0), 0)
        wait_until(
            lambda: not window.update_job and window.plan and window.update_button.isEnabled()
        )
        assert window.plan.instance == game
        monkeypatch.setattr(
            qt.QMessageBox, "exec", lambda self: qt.QMessageBox.StandardButton.Cancel
        )
        window.update_button.click()
        assert not window.plan.target.exists() and not window.update_job
        monkeypatch.setattr(qt.QMessageBox, "exec", lambda self: qt.QMessageBox.StandardButton.Ok)
        window.update_button.click()
        wait_until(lambda: not window.update_job and not window.plan)
        assert not prism.inspect_mod(game).changes
    finally:
        window.close()
        wait_until(lambda: window.closed)
