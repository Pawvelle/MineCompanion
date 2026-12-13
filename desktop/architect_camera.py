"""Native workbench view controls. All display choices stay local to a preview."""

import math
from string import Template
from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QWidget,
)

from .appearance import DARK, LIGHT, icon
from .architect_text import message
from .architect_view import Viewport
from .choice import ChoiceBox
from .i18n import language

if TYPE_CHECKING:
    from companion.architect.agent import Project


class CameraBar(QWidget):
    """Share a single camera with the workbench rather than copying state into a dialog."""

    def __init__(self, view: Viewport):
        super().__init__()
        self.view = view
        self.icons = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.setFixedHeight(36)
        self.preset = ChoiceBox()
        self.preset.setObjectName("compact")
        self.preset.setAccessibleName(language("预览视角", "Camera view"))
        for zh, en in (
            ("外观", "Exterior"),
            ("正面", "Front"),
            ("侧面", "Side"),
            ("俯视", "Top"),
            ("楼层平面", "Floor"),
            ("剖面", "Section"),
            ("版本差异", "Changes"),
            ("背面", "Rear"),
            ("等距", "Isometric"),
            ("鸟瞰", "Aerial"),
        ):
            self.preset.addItem(language(zh, en))
        self.preset.setFixedWidth(116)
        row.addWidget(self.preset)

        def button(name: str, zh: str, en: str, *, checkable=False) -> QPushButton:
            control = QPushButton()
            control.setObjectName("quiet")
            control.setAccessibleName(language(zh, en))
            control.setToolTip(control.accessibleName())
            control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            control.setCheckable(checkable)
            control.setFixedSize(31, 31)
            control.setIconSize(QSize(17, 17))
            self.icons[control] = name
            row.addWidget(control)
            return control

        self.out = button("minus", "缩小", "Zoom out")
        self.inside = button("plus", "放大", "Zoom in")
        self.out.clicked.connect(lambda: view.zoom(0.8))
        self.inside.clicked.connect(lambda: view.zoom(1.25))
        self.layer = QSlider(Qt.Orientation.Horizontal)
        self.layer.setMinimumWidth(36)
        self.layer.setAccessibleName(language("查看高度", "Slice level"))
        self.layer.setToolTip(
            language(
                "按蓝图局部高度裁切。楼层平面只显示选中一层。",
                "Clip by local blueprint height. Floor view isolates the selected level.",
            )
        )
        row.addWidget(self.layer, 1)
        self.level = QLabel()
        self.level.setObjectName("caption")
        self.level.setFixedWidth(40)
        self.level.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.level)
        self.relief = button("light", "光影预览", "Directional light", checkable=True)
        self.night = button("night", "夜景预览", "Night preview", checkable=True)
        self.terrain = button("terrain", "勘测地形叠加", "Terrain overlay", checkable=True)
        self.options = button("settings", "边界与构件高亮", "Bounds and part highlights")
        self.fit = button("fit", "复位并适应窗口", "Reset and fit to window")
        self.fit.clicked.connect(self.reset)
        view.resetRequested.connect(self.reset)
        self.options.setMenu(QMenu(self.options))
        self.menu = self.options.menu()
        self.bounds = self.menu.addAction(language("建筑边界与正面", "Bounds and front edge"))
        self.bounds.setCheckable(True)
        self.parts = self.menu.addMenu(language("高亮构件", "Highlight part"))
        self.sections = []
        self.parts.triggered.connect(lambda action: self.view.change(focus=action.data() or ""))
        self.preset.currentIndexChanged.connect(self.angle)
        self.layer.valueChanged.connect(self.clip)
        self.bounds.toggled.connect(lambda v: view.change(bounds=v))
        self.relief.toggled.connect(lambda v: view.change(relief=v))
        self.night.toggled.connect(lambda v: view.change(night=v))
        self.terrain.toggled.connect(lambda v: view.change(terrain=v))
        self.theme(False)
        self._compact()
        self.setMinimumWidth(385)
        self.setEnabled(False)

    def _compact(self) -> None:
        self.out.setVisible(self.width() >= 480)
        self.inside.setVisible(self.width() >= 480)

    def resizeEvent(self, event):
        self._compact()

    def theme(self, light: bool) -> None:
        colors = LIGHT if light else DARK
        for control, name in self.icons.items():
            asset = icon(name, 17, colors["secondary"])
            if control.isCheckable():
                active = icon(name, 17, colors["accent"])
                asset.addPixmap(active.pixmap(34), asset.Mode.Normal, asset.State.On)
            control.setIcon(asset)
        self.setStyleSheet(
            Template(
                """
            QPushButton#quiet { padding: 0px; min-height: 0px; }
            QPushButton#quiet:checked { background: $selected; }
            QPushButton#quiet::menu-indicator { image: none; width: 0; }
            QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: $line; }
            QSlider::sub-page:horizontal { background: $border; border-radius: 2px; }
            QSlider::handle:horizontal {
                width: 12px; margin: -4px 0; border-radius: 6px; background: $secondary;
            }
            QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {
                background: $accent;
            }
        """
            ).substitute(colors)
        )
        self.view.change(dark=not light)

    def bind(self, project: "Project") -> None:
        scene = self.view.scene
        if scene is None:
            self.setEnabled(False)
            return
        scene.meta = project.meta
        self.preset.model().item(6).setEnabled(scene.previous is not None)
        self.parts.clear()
        for section in self.sections:
            section.deleteLater()
        self.sections.clear()
        if hasattr(self, "group"):
            self.group.deleteLater()
        self.group = QActionGroup(self.parts)
        # Older exports can list named parts without an ownership mask.
        # Preserve the preview and never infer ownership from a bounding box.
        if project.meta.get("parts"):
            components = project.meta["parts"] if project.meta.get("spans") else {}
        else:
            nodes = (project.meta.get("assembly") or {}).get("components") or {}
            components = {key: node for key, node in nodes.items() if node.get("first")}
        self.unselected = self.parts.addAction(language("不高亮", "No highlight"))
        self.unselected.setCheckable(True)
        self.group.addAction(self.unselected)
        self.parts.setTitle(
            language("高亮构件", "Highlight part")
            if project.meta.get("parts")
            else language("高亮首个实例范围", "Highlight first instance bounds")
        )
        for index, (key, part) in enumerate(components.items()):
            if len(components) <= 24:
                menu = self.parts
            elif index % 24 == 0:
                menu = self.parts.addMenu(f"{index + 1} – {min(index + 24, len(components))}")
                self.sections.append(menu)
            label = str(part.get("label") or key)
            action = menu.addAction(message(label).replace("&", "&&"))
            action.setProperty("partLabel", label)
            action.setCheckable(True)
            action.setData(key)
            self.group.addAction(action)
        self.relief.setChecked(bool(project.meta.get("parts") or project.meta.get("route")))
        self.setEnabled(True)
        self.reset()

    def retranslate(self) -> None:
        if hasattr(self, "group"):
            for action in self.group.actions():
                if label := action.property("partLabel"):
                    action.setText(message(label).replace("&", "&&"))

    def reset(self) -> None:
        scene = self.view.scene
        if not scene:
            return
        with QSignalBlocker(self.preset):
            self.preset.setCurrentIndex(0)
        self.night.setChecked(False)
        self.bounds.setChecked(False)
        self.terrain.setChecked(bool(scene.plan and scene.survey))
        if hasattr(self, "unselected"):
            self.unselected.setChecked(True)
        self.view.reset()
        self.view.change(terrain=self.terrain.isChecked(), relief=self.relief.isChecked())
        self.angle(0)

    def clip(self) -> None:
        single = self.preset.currentIndex() == 4
        y = self.layer.value()
        top = not single and y == self.layer.maximum()
        self.level.setText(language("全部", "All") if top else f"Y {y}")
        self.view.change(layer=-1 if top else y, floor=single)

    def angle(self, index: int) -> None:
        scene = self.view.scene
        if not scene:
            return
        changes = index == 6 and scene.previous is not None
        yaw, pitch = {
            1: (0, 0),
            2: (math.pi / 2, 0),
            3: (0, math.pi / 2),
            4: (0, math.pi / 2),
            5: (0.22, 0.21),
            7: (math.pi, 0),
            8: (math.pi / 4, math.asin(1 / math.sqrt(3))),
            9: (0.55, math.pi / 3),
        }.get(index, (0.55, 0.32))
        self.terrain.setEnabled(scene.plan is not None and not changes)
        self.parts.setEnabled(len(self.group.actions()) > 1 and not changes)
        if scene.plan and not changes:
            yaw += scene.plan.turns * math.pi / 2
        self.view.change(
            yaw=yaw,
            pitch=pitch,
            cut=index == 5,
            changes=changes,
            pan=(0.0, 0.0),
            zoom=1.0,
        )
        with QSignalBlocker(self.layer):
            self.layer.setMaximum(scene.size(changes)[1] - 1)
            self.layer.setValue(
                min(1, self.layer.maximum()) if index == 4 else self.layer.maximum()
            )
        self.clip()
