"""Render a surveyed grid on the controller worker, then mark each proposal in Qt."""

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from companion.architect.agent import Project
from companion.architect.site import Plan, Survey


def changes(plan: Plan) -> str:
    s = plan.stats
    foundation = s.get("foundation", len(plan.foundation))
    path = s.get("path", len(plan.approach))
    removals = len(plan.foundation) + len(plan.approach) - foundation - path
    return (
        f"朝向 {plan.turns * 90}° · 高差 {s.get('relief', 0)} 格 · 地基 {foundation:,} 格"
        f" · 入口 {path:,} 格 · 额外清除 {removals:,} 格\n"
        f"替换原有状态 {len(plan.originals):,} 格，含浅挖 {s.get('cut', 0)} 格"
        f" · 区内保护柱 {s.get('protected', 0):,}"
    )


def heightmap(site: Survey) -> QImage:
    n = site.radius * 2 + 1
    x0, z0, *_ = site.bounds
    image = QImage(n, n, QImage.Format.Format_RGB32)
    image.fill(QColor("#252932"))
    palette = {"tree": "#285449", "water": "#479fd8", "road": "#d79a63"}
    lo, hi = site.stats["elevation"]
    for (x, z), column in site.columns.items():
        status = column.status
        value = (column.y - lo) / max(1, hi - lo)
        color = QColor(palette.get(status, "#c85b6c"))
        if status in {"cover", "ground"}:
            color = QColor.fromRgbF(0.37 + 0.57 * value, 0.57 + 0.32 * value, 0.43 + 0.28 * value)
        image.setPixelColor(x - x0, z - z0, color)
    return image


class SiteDialog(QDialog):
    def __init__(self, parent, project: Project, image: QImage):
        super().__init__(parent)
        self.setObjectName("content")
        self.setWindowTitle("地形与候选 · 北向上")
        self.project = project
        self.base = QPixmap.fromImage(image.scaled(344, 344))
        self.map = QLabel()
        self.map.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.choices = QComboBox()
        for i, plan in enumerate(project.choices):
            self.choices.addItem(
                f"方案 {i + 1} · {plan.origin} · {plan.turns * 90}°"
                f" · 评分 {plan.stats.get('score', 0):.1f}"
            )
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        layout = QVBoxLayout(self)
        layout.addWidget(self.map)
        layout.addWidget(QLabel("浅色高地   深绿树木   蓝色水域   红色禁建   黑色未知   白点玩家"))
        layout.addWidget(self.choices)
        layout.addWidget(self.details)
        filters = QHBoxLayout()
        self.rotation = QComboBox()
        self.rotation.addItems(["沿用候选方向", "朝北 0°", "朝东 90°", "朝南 180°", "朝西 270°"])
        self.level = QComboBox()
        self.level.addItems(["默认起伏", "高差 ≤ 3", "高差 ≤ 8", "高差 ≤ 16"])
        self.no_cut = QCheckBox("禁止浅挖")
        for field in (self.rotation, self.level, self.no_cut):
            filters.addWidget(field)
        layout.addLayout(filters)
        layout.addWidget(QLabel("更改条件会重新勘测和选址，施工前请核对新范围。"))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not project.activity)
        layout.addWidget(buttons)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("选择或重算")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
        self.choices.currentIndexChanged.connect(self.show_plan)
        self.choices.setCurrentIndex(
            next((i for i, p in enumerate(project.choices) if p is project.plan), 0)
        )
        self.show_plan(self.choices.currentIndex())

    def preferences(self) -> dict:
        result = {}
        if rotation := self.rotation.currentIndex():
            result["rotations"] = ((rotation - 1) * 90,)
        if level := self.level.currentIndex():
            result["max_relief"] = (0, 3, 8, 16)[level]
        if self.no_cut.isChecked():
            result["allow_cut"] = False
        return result

    def show_plan(self, index):
        pic = self.base.copy()
        site = self.project.survey
        left, top, *_ = site.bounds
        scale = pic.width() / (site.radius * 2 + 1)
        with QPainter(pic) as painter:
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.drawEllipse(QRect(pic.width() // 2 - 2, pic.height() // 2 - 2, 4, 4))
            if index >= 0:
                plan = self.project.choices[index]
                x, _, z, u, _, v = plan.bounds
                painter.setPen(QPen(QColor("#ffdc70"), 2))
                painter.drawRect(
                    QRect(
                        round((x - left) * scale),
                        round((z - top) * scale),
                        round((u - x + 1) * scale),
                        round((v - z + 1) * scale),
                    )
                )
                if entry := plan.stats.get("entry"):
                    painter.setPen(QPen(QColor("#fffcfa"), 5))
                    painter.drawPoint(
                        round((entry[0] - left) * scale), round((entry[2] - top) * scale)
                    )
                penalties = plan.stats.get("penalties", {})
                names = dict(
                    relief="起伏",
                    slope="坡度",
                    fill="填筑",
                    cut="浅挖",
                    cover="植被",
                    path="通路",
                    distance="距离",
                    sightline="视线",
                )
                detail = "   ".join(f"{names.get(k, k)} {v:g}" for k, v in penalties.items())
                self.details.setText(changes(plan) + "\n评分扣减  " + detail)
            else:
                self.details.setText(self.project.message or "没有可用场地，请重新勘测。")
        self.map.setPixmap(pic)
