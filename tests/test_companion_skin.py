"""Client-only skin regressions. No Minecraft process, accounts or real preferences."""

import json
import os
import struct
import time
import zlib
from concurrent.futures import Future

import pytest

pytest.importorskip("PySide6.QtSvg")

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from companion.mock_controller import MockController
from desktop.app import Window
from desktop.skin_panel import preview
from desktop.skins import ASSETS, Skin, decode, parts, skin_session
from scripts.build_skin import ENTITY, sheet


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    monkeypatch.setenv("MINECOMPANION_WRAPPER", str(os.getppid()))
    monkeypatch.setenv("MINECOMPANION_REDUCE_MOTION", "0")
    app = QApplication.instance() or QApplication([])
    w = Window(MockController())
    w.show()
    app.processEvents()
    try:
        yield w
    finally:
        w.close()
        end = time.monotonic() + 4
        while not w.closed and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        assert w.closed


@pytest.mark.parametrize(("model", "width"), [("classic", 4), ("slim", 3)])
def test_official_sheet_layers_and_uv(model, width):
    path = ASSETS / f"companion_{model}.png"
    assert path.read_bytes() == (ENTITY / path.name).read_bytes()
    image = Skin(model).image()
    assert image == sheet(model)
    assert image.width() == image.height() == 64
    used = set()
    for key, part in parts(model).items():
        if "arm" in key:
            assert part.width == width
        for outer in (True, False):
            visible = []
            for x, y, w, h in part.faces(outer).values():
                for i in range(x, x + w):
                    for j in range(y, y + h):
                        assert i < 64 and j < 64 and (i, j) not in used
                        used.add((i, j))
                        visible.append(image.pixelColor(i, j).alpha())
            assert max(visible) == 255
            assert min(visible) == (0 if outer else 255)
    for x in (10, 13):
        for y in (12, 13):
            assert image.pixelColor(x, y).name() == "#312936"
            assert image.pixelColor(x + 32, y).alpha() == 0
    for x in (9, 14):
        assert image.pixelColor(x, 13).name() == "#ffafb9"
    # The icon's screen-right clip is on the character's left, on both layers.
    for outer in (False, True):
        faces = parts(model)["head"].faces(outer)
        left = image.copy(*faces["left"])
        right = image.copy(*faces["right"])
        for y in range(3):
            for x in range(3):
                expected = "#ce527c" if x == y or x + y == 2 else "#fff4f6"
                assert left.pixelColor(1 + x, 2 + y).name() == expected
                hair = right.pixelColor(4 + x, 2 + y)
                assert hair.alpha() == 255
                assert hair.name() in {"#fff4f6", "#ffe1e8", "#ffcad9"}
        assert all(right.pixelColor(x, y).name() != "#ce527c" for x in range(8) for y in range(8))
    assert preview(Skin(model)) != preview(Skin(model), back=True)


@pytest.mark.parametrize("model", ["classic", "slim"])
def test_official_hair_part_and_pleats(model):
    image = Skin(model).image()
    uv = parts(model)

    def tile(name, face, outer):
        return image.copy(*uv[name].faces(outer)[face])

    # The raised fringe opens on the same side as the part, above the eyes.
    fringe = tile("head", "front", True)
    assert [fringe.pixelColor(x, 2).alpha() for x in (3, 4, 5)] == [255, 0, 255]
    face = tile("head", "front", False)
    assert face.pixelColor(4, 2) == face.pixelColor(3, 3)
    crown = tile("head", "top", True)
    assert crown.pixelColor(4, 5).alpha() == 0
    assert len({crown.pixel(x, 7) for x in range(8)}) >= 3
    # The pleats continue across the torso/leg UV boundary in both layers.
    for outer in (False, True):
        for side, legs in (
            ("front", ("right_leg", "left_leg")),
            ("back", ("left_leg", "right_leg")),
        ):
            hem = tile("body", side, outer)
            for start, leg in zip((0, 4), legs, strict=True):
                skirt = tile(leg, side, outer)
                assert hem.copy(start, 11, 4, 1) == skirt.copy(0, 0, 4, 1)


@pytest.mark.parametrize("model", ["classic", "slim"])
def test_pink_crown_continues_into_fringe(model):
    image = Skin(model).image()
    for outer in (False, True):
        faces = parts(model)["head"].faces(outer)
        crown = image.copy(*faces["top"])
        front = image.copy(*faces["front"])
        assert crown.copy(0, 7, 8, 1) == front.copy(0, 0, 8, 1)
        for y in range(8):
            row = [crown.pixelColor(x, y) for x in range(8)]
            visible = [color for color in row if color.alpha()]
            assert len({color.name() for color in visible}) >= 2
            assert all(color.red() > color.blue() > color.green() for color in visible)


@pytest.mark.parametrize("model", ["classic", "slim"])
def test_original_skirt_hem_on_both_layers(model):
    image = Skin(model).image()
    for name in ("left_leg", "right_leg"):
        leg = parts(model)[name]
        for outer in (False, True):
            faces = leg.faces(outer)
            for side in ("front", "back", "left", "right"):
                tile = image.copy(*faces[side])
                # Only the outer front and back have a pale trim over the pink hem.
                panel = side in ("front", "back")
                trim = "#efe6ee" if outer and panel else "#ffcbda"
                for x in range(tile.width()):
                    column = [tile.pixelColor(x, y).name() for y in range(tile.height())]
                    assert column[2] == trim
                    assert tile.pixelColor(x, 2).alpha() == 255
                    assert not {"#d3bfd1", "#c7b4c8"}.intersection(column)


@pytest.mark.parametrize("back", [False, True])
def test_preview_hair_part_does_not_show_background(back):
    image = preview(Skin(), back=back, size=740)
    # Scan the centre of the crown from its silhouette down to the forehead.
    # Openings in the hat should reveal the hair beneath, even on dark themes.
    for x in range(310, 430):
        alpha = [image.pixelColor(x, y).alpha() for y in range(90)]
        assert 255 in alpha
        assert min(alpha[alpha.index(255) :]) > 0


def test_import_validation_and_independent_saved_copy(monkeypatch, tmp_path):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    original = (ASSETS / "companion_slim.png").read_bytes()
    path = tmp_path / "private-name.png"
    path.write_bytes(original)
    skin = Skin.custom(path, "slim")
    skin.save()
    path.unlink()
    assert Skin.load() == skin and Skin.load().image() == Skin().image()
    config = tmp_path / "companion-skin.json"
    assert path.name not in config.read_text()
    corrupted = bytearray(original)
    corrupted[-8] ^= 1
    chunk = b"acTL" + struct.pack(">II", 2, 0)
    animated = original[:33] + struct.pack(">I", 8) + chunk + struct.pack(">I", zlib.crc32(chunk))
    for bad in (
        b"not a PNG",
        bytes(corrupted),
        original[:-1],
        original + b"extra",
        animated + original[33:],
        original[:16] + b"\xff" * 4 + original[20:],
        original + bytes(512 * 1024),
    ):
        path.write_bytes(bad)
        with pytest.raises(ValueError):
            Skin.custom(path, "slim")
    blank = QImage(64, 64, QImage.Format.Format_RGBA8888)
    blank.fill(Qt.GlobalColor.transparent)
    assert blank.save(str(path))
    with pytest.raises(ValueError):
        decode(path.read_bytes(), "classic")
    assert Skin.load() == skin
    for invalid in ("[]", "{", '{"model":"bad"}', '{"model":"classic","png":"***"}'):
        config.write_text(invalid)
        with pytest.raises(ValueError):
            Skin.load()


def test_switch_and_restore_without_touching_launch_profile(client, tmp_path, monkeypatch):
    client.resize(750, 510)
    client.navigation.button(8).click()
    panel = client.outfit
    assert panel.isVisible() and panel.skin == Skin() and not panel.reset.isEnabled()
    assert not client.save_profile_button.isVisible()
    original = panel.portrait.image
    panel.turn.click()
    assert panel.portrait.image != original
    panel.turn.click()
    panel.model.setCurrentIndex(panel.model.findData("classic"))
    assert Skin.load().model == "classic" and panel.portrait.image != original
    panel.import_file(ASSETS / "companion_classic.png")
    custom = Skin.load()
    assert custom.png and custom == panel.skin
    panel.import_file(tmp_path / "missing.png")
    assert Skin.load() == custom and panel.skin == custom

    def failure(self):
        raise OSError("read only")

    with monkeypatch.context() as changes:
        changes.setattr(Skin, "save", failure)
        panel.reset.click()
        assert panel.skin == Skin.load() == custom
        assert panel.model.currentData() == "classic"
    panel.reset.click()
    assert Skin.load() == Skin() and panel.portrait.image == original
    assert not (tmp_path / "launcher-config.json").exists()
    assert "png" not in json.loads((tmp_path / "companion-skin.json").read_bytes())


def test_binding_is_private_to_the_session(tmp_path, monkeypatch):
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    binding = tmp_path / "skin-session.json"
    with skin_session("one", "123/world", 12345):
        assert json.loads(binding.read_text()) == {
            "session": "one",
            "world": "123/world",
            "port": 12345,
        }
        binding.write_text('{"session":"two"}')
    assert binding.exists()
    with pytest.raises(RuntimeError), skin_session("three", "123/other", 12346):
        raise RuntimeError("startup failed")
    assert not binding.exists()


def test_startup_failure_and_automatic_home_blink(client):
    client.refreshing = Future()
    client.refreshing.set_exception(RuntimeError("test failure"))
    client.refresh()
    assert client.opening.done and "无法读取" in client.status.text()
    client.showMinimized()
    QApplication.processEvents()
    assert not client.mark.idle.isActive()
    client.showNormal()
    QApplication.processEvents()
    assert client.mark.idle.isActive() and not client.opening.isVisible()
    client._navigate(7)
    assert not client.mark.idle.isActive()
    assert not hasattr(client, "motion")
    client.theme_combo.setCurrentIndex(client.theme_combo.findData("light"))
    client._navigate(0)
    assert client.light and client.mark.idle.isActive()


def test_startup_deadline_returns_control(client):
    client.opening.deadline.timeout.emit()
    assert client.opening.done and client.isEnabled()
    assert "运行日志" in client.details.text()


def test_corrupt_choice_can_be_reset_from_settings(client, tmp_path):
    path = tmp_path / "companion-skin.json"
    path.write_text('{"model":"slim","png":"bad"}')
    client._navigate(8)
    assert client.outfit.reset.isEnabled()
    assert "不可用" in client.outfit.note.text()
    client.outfit.reset.click()
    assert Skin.load() == Skin()
    assert json.loads(path.read_text()) == {"model": "slim"}


def test_world_error_never_strands_the_startup_overlay(client):
    client.scan = Future()
    client.scan.set_exception(OSError("mock discovery failure"))
    client.refresh()
    assert client.opening.done and client.world.reason == "manual"
    assert client.isEnabled() and "游戏连接" in client.world.message
