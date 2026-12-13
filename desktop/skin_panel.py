"""Orthographic skin preview using the same UVs as the exported textures."""

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QTransform
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .choice import ChoiceBox
from .i18n import language
from .skins import Skin, parts


def preview(skin: Skin, back: bool = False, size: int = 640) -> QImage:
    source = skin.image()
    canvas = QImage(size * 2, size * 2, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.GlobalColor.transparent)
    yaw, pitch = math.radians(27), math.radians(16)
    unit = size * 2 / 37

    def point(x: float, y: float, z: float) -> QPointF:
        dx = x * math.cos(yaw) - z * math.sin(yaw)
        depth = x * math.sin(yaw) + z * math.cos(yaw)
        dy = (y - 16) * math.cos(pitch) + depth * math.sin(pitch)
        return QPointF(size + unit * dx, size + unit * dy)

    sign = -1 if back else 1
    with QPainter(canvas) as painter:
        # Within each row draw the farther limb first. Hats and sleeves expand
        # independently, so transparent areas show the base at the correct depth.
        pieces = sorted(parts(skin.model).items(), key=lambda p: (-p[1].y, p[1].x * sign))
        for name, part in pieces:
            for outer in (False, True):
                extra = (0.5 if name == "head" else 0.25) if outer else 0
                cx = part.x * sign
                a = cx - part.width / 2 - extra
                b = 2 * cx - a
                z = part.depth / 2 + extra
                t, bottom = part.y - extra, part.y + part.height + extra
                front = point(a, t, z)
                corner = point(b, t, z)
                far = point(b, t, -z)
                for face, start, end, down, shade in (
                    ("top", point(a, t, -z), far, front, 0),
                    ("right" if back else "left", corner, far, point(b, bottom, z), 48),
                    ("back" if back else "front", front, corner, point(a, bottom, z), 0),
                ):
                    tile = source.copy(*part.faces(outer)[face])
                    if back and face == "top":
                        tile = tile.flipped(Qt.Orientation.Horizontal | Qt.Orientation.Vertical)
                    if shade:
                        with QPainter(tile) as tint:
                            tint.setCompositionMode(
                                QPainter.CompositionMode.CompositionMode_SourceAtop
                            )
                            tint.fillRect(tile.rect(), QColor(0, 0, 0, shade))
                    u, v = end - start, down - start
                    painter.setTransform(
                        QTransform(u.x(), u.y(), v.x(), v.y(), start.x(), start.y())
                    )
                    painter.drawImage(QRectF(0, 0, 1, 1), tile)
    return canvas.scaledToWidth(size, Qt.TransformationMode.SmoothTransformation)


class Portrait(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(160, 250)
        self.setAccessibleName(language("伙伴皮肤预览", "Companion skin preview"))

    def paintEvent(self, _event) -> None:
        size = min(self.height(), self.width() * 1.55, 390)
        target = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(target, self.image)


class SkinPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.skin: Skin | None = None
        self.back = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 4)
        layout.setSpacing(26)
        stage = QWidget()
        stage.setObjectName("stage")
        scene = QVBoxLayout(stage)
        self.portrait = Portrait()
        scene.addWidget(self.portrait, 1)
        self.turn = QPushButton(language("查看背面", "Show back"))
        self.turn.setObjectName("quiet")
        self.turn.clicked.connect(self._turn)
        scene.addWidget(self.turn, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(stage, 10)
        options = QVBoxLayout()
        layout.addLayout(options, 11)
        options.setSpacing(12)
        options.addStretch()
        self.title = QLabel()
        self.title.setObjectName("brand")
        options.addWidget(self.title)
        self.model = ChoiceBox()
        self.model.setAccessibleName(language("手臂模型", "Arm model"))
        self.model.addItem(language("Slim   ·   纤细手臂", "Slim   ·   Narrow arms"), "slim")
        self.model.addItem(
            language("Classic   ·   标准手臂", "Classic   ·   Standard arms"), "classic"
        )
        options.addWidget(self.model)
        self.upload = QPushButton(language("导入 PNG 皮肤", "Import PNG skin"))
        self.upload.setObjectName("primary")
        self.upload.clicked.connect(self._choose)
        options.addWidget(self.upload)
        self.reset = QPushButton(language("恢复官方默认", "Restore default skin"))
        self.reset.clicked.connect(lambda: self._apply(Skin()))
        options.addWidget(self.reset)
        self.note = QLabel()
        self.note.setObjectName("secondary")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(44)
        options.addWidget(self.note)
        options.addSpacing(8)
        info = QLabel(
            language(
                "新版官方皮肤需要 Mod 0.1.12 或更新版本。离线伙伴实时换装，仅本机可见。",
                "The new default skin requires mod 0.1.12 or later. "
                "Offline companions update instantly, visible only on this device.",
            )
        )
        info.setWordWrap(True)
        info.setObjectName("caption")
        options.addWidget(info)
        options.addStretch()
        self.model.currentIndexChanged.connect(self._model_changed)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.skin is None:
            try:
                self._apply(Skin.load(), save=False)
            except ValueError as exc:
                self._apply(Skin(), save=False)
                self.note.setText(str(exc))
                self.reset.setEnabled(True)

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, language("导入 64 × 64 皮肤", "Import a 64 × 64 skin"), "", "PNG (*.png *.PNG)"
        )
        if path:
            self.import_file(Path(path))

    def import_file(self, path: Path) -> None:
        try:
            skin = Skin.custom(path, self.model.currentData())
        except ValueError as exc:
            self.note.setText(str(exc))
        except OSError:
            self.note.setText(
                language(
                    "无法读取该文件，请检查访问权限。",
                    "Couldn’t read this file. Check your permissions.",
                )
            )
        else:
            self._apply(skin)

    def _model_changed(self) -> None:
        if self.skin is not None:
            self._apply(Skin(self.model.currentData(), self.skin.png))

    def _turn(self) -> None:
        if self.skin is None:
            return
        self.back = not self.back
        self.turn.setText(
            language("查看正面", "Show front") if self.back else language("查看背面", "Show back")
        )
        self._apply(self.skin, save=False)

    def _apply(self, skin: Skin, save: bool = True) -> None:
        try:
            image = preview(skin, self.back, 800)
            if save:
                skin.save()
        except (OSError, ValueError) as exc:
            self.note.setText(
                str(exc)
                if isinstance(exc, ValueError)
                else language(
                    "无法保存，请检查目录权限。", "Couldn’t save. Check folder permissions."
                )
            )
        else:
            self.skin = skin
            self.title.setText(
                language("自定义皮肤", "Custom skin")
                if skin.png
                else language("官方皮肤", "Default skin")
            )
            self.portrait.image = image
            self.portrait.update()
            self.reset.setEnabled(skin != Skin())
            self.note.setText(
                language("已保存到本机。", "Saved on this device.")
                if save
                else language(
                    "选择匹配的手臂模型，导入 64 × 64 PNG。",
                    "Choose the matching arm model, then import a 64 × 64 PNG.",
                )
            )
        self.turn.setEnabled(self.skin is not None)
        with QSignalBlocker(self.model):
            self.model.setCurrentIndex(
                self.model.findData(self.skin.model if self.skin else "slim")
            )
