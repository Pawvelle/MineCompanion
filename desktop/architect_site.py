"""Terrain and placement rasters are built in the worker. Qt draws only the live markers."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from companion.architect.agent import Project
from companion.architect.site import Plan, Survey
from companion.architect.terrain import FRONT

from .model_panel import language

_COLORS = {
    "tree": "#285449",
    "water": "#479fd8",
    "blocked": "#be5767",
    "unknown": "#252932",
    "footprint": "#ffe796",
    "foundation": "#e79c46",
    "walkway": "#faf9f4",
}
_ORIENTATION = ("北", "东", "南", "西")


def changes(plan: Plan) -> str:
    s = plan.stats
    foundation = s.get("foundation", len(plan.foundation))
    path = s.get("path", len(plan.approach))
    removals = len(plan.foundation) + len(plan.approach) - foundation - path
    return (
        f"朝向 {plan.turns * 90}° · 高差 {s.get('relief', 0)} 格 · 地基 {foundation:,} 格"
        f" · 入口 {path:,} 格 · 额外清除 {removals:,} 格\n"
        f"替换原有状态 {len(plan.originals):,} 格，含浅挖 {s.get('cut', 0)} 格"
        f" · 勘测区保护列 {s.get('protected', 0):,}"
    )


def _layer(image: QImage, plan: Plan, site: Survey) -> QImage:
    """Each pixel is one surveyed column. Preserve courtyards and other holes."""
    result = image.copy()
    x0, z0, *_ = site.bounds
    body = QColor(_COLORS["footprint"]).rgb()
    pier = QColor(_COLORS["foundation"]).rgb()
    path = QColor(_COLORS["walkway"]).rgb()
    for x, _, z in plan.ground:
        result.setPixel(x - x0, z - z0, body)
    for x, z in {(x, z) for (x, _, z), b in plan.foundation.items() if b != "air"}:
        result.setPixel(x - x0, z - z0, pier)
    for x, _, z in plan.stats.get("walkway", ()):
        result.setPixel(x - x0, z - z0, path)
    return result


def heightmap(
    site: Survey, choices: tuple[Plan, ...] | None = None
) -> QImage | tuple[QImage, tuple[QImage, ...]]:
    n = site.radius * 2 + 1
    x0, z0, *_ = site.bounds
    image = QImage(n, n, QImage.Format.Format_RGB32)
    palette = {k: QColor(v).rgb() for k, v in _COLORS.items()}
    image.fill(palette["unknown"])
    lo, hi = site.stats["elevation"] or (0, 0)
    heights = {}
    for (x, z), column in site.columns.items():
        status = column.status
        if status in {"cover", "ground"}:
            # Subtle relief shading from the west. Never interpolate an unknown cell.
            west = site.columns.get((x - 1, z), column)
            grade = min(2, max(-2, column.y - west.y))
            key = column.y, grade
            if key not in heights:
                value = (column.y - lo) / max(1, hi - lo)
                shade = grade * 0.036
                heights[key] = QColor.fromRgbF(
                    0.30 + 0.47 * value + shade,
                    0.49 + 0.34 * value + shade,
                    0.41 + 0.21 * value + shade,
                ).rgb()
            color = heights[key]
        else:
            color = palette.get(status, palette["blocked"])
        image.setPixel(x - x0, z - z0, color)
    if choices is None:
        return image
    return image, tuple(_layer(image, plan, site) for plan in choices)


class _Map(QWidget):
    def __init__(self, site: Survey, image: QImage):
        super().__init__()
        self.site = site
        self.image = image
        self.zoom = False
        self.plan: Plan | None = None
        self.setMinimumSize(255, 255)
        self.setAccessibleName(
            language(
                "北向上地形图，圆点为玩家，箭头为建筑正面",
                "North-up map. Dot marks the player, arrow shows the front of the building.",
            )
        )

    def paintEvent(self, event):
        left, top, *_ = self.site.bounds
        span = self.image.width()
        size = min(self.width(), self.height())
        rect = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        src = QRectF(0, 0, span, span)
        if self.plan and self.zoom:
            x, _, z, u, _, v = self.plan.bounds
            crop = min(span, max(u - x + 1, v - z + 1, 16) + 16)
            i = min(span - crop, max(0, (x + u + 1 - crop) // 2 - left))
            j = min(span - crop, max(0, (z + v + 1 - crop) // 2 - top))
            src = QRectF(i, j, crop, crop)

        def point(x, z):
            offset = QPointF(x + 0.5 - left - src.x(), z + 0.5 - top - src.y())
            return rect.topLeft() + offset * (size / src.width())

        with QPainter(self) as painter:
            painter.drawImage(rect, self.image, src)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setClipRect(rect)
            dark, light = QColor(_COLORS["unknown"]), QColor(_COLORS["walkway"])
            px, _, pz = self.site.world.player
            painter.setBrush(light)
            painter.setPen(QPen(dark, 1.5))
            painter.drawEllipse(point(px, pz), 4.5, 4.5)
            if self.plan and (entry := self.plan.stats.get("entry")):
                tip = point(entry[0], entry[2])
                dx, dz = FRONT[self.plan.turns]
                direction = QPointF(dx, dz)
                start = tip - direction * 12
                for pen in (QPen(dark, 4), QPen(light, 2)):
                    painter.setPen(pen)
                    painter.drawLine(start, tip)
                    for side in (-4, 4):
                        painter.drawLine(tip, tip - direction * 4 + QPointF(dz, -dx) * side)


def _label(text: str, role: str = "caption") -> QLabel:
    label = QLabel(text)
    label.setObjectName(role)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class _Choices(QButtonGroup):
    def currentIndex(self) -> int:
        return self.checkedId()

    def setCurrentIndex(self, index: int) -> None:
        if button := self.button(index):
            button.click()


class SiteDialog(QDialog):
    def __init__(self, parent, project: Project, image):
        super().__init__(parent)
        self.setObjectName("content")
        self.setWindowTitle("地形与候选场地")
        self.resize(796, 556)
        self.project = project
        site = project.survey
        if isinstance(image, QImage):
            self.base = image
            self.layers = tuple(_layer(image, p, site) for p in project.choices)
        else:
            self.base, self.layers = image
        self.map = _Map(site, self.base)
        stats = site.stats
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)
        title = QHBoxLayout()
        title.addWidget(_label("场地对比", "title"))
        title.addStretch()
        title.addWidget(
            _label(
                f"勘测半径 {site.radius} 格    已知 {stats['known']:,} 列"
                f"    未知 {stats['unknown']:,} 列"
            )
        )
        root.addLayout(title)
        body = QHBoxLayout()
        body.setSpacing(24)
        root.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 1)
        head = QHBoxLayout()
        left.addLayout(head)
        lo, hi = stats["elevation"] or ("—", "—")
        head.addWidget(_label(f"北向上  ·  高度 {lo} – {hi}  ·  浅色为高地", "secondary"))
        head.addStretch()
        self.zoom = QCheckBox("局部放大")
        self.zoom.setEnabled(bool(project.choices))
        self.zoom.toggled.connect(self._zoom)
        head.addWidget(self.zoom)
        left.addWidget(self.map, 1)
        legend = QGridLayout()
        legend.setHorizontalSpacing(6)
        legend.setVerticalSpacing(6)
        left.addLayout(legend)
        entries = ("树木", "水域", "禁建", "未知", "占地", "地基", "通路", "玩家")
        for i, (key, text) in enumerate(zip([*_COLORS, "player"], entries, strict=True)):
            square = QPixmap(24, 24)
            square.setDevicePixelRatio(2)
            square.fill(Qt.GlobalColor.transparent)
            with QPainter(square) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setBrush(QColor(_COLORS.get(key, _COLORS["walkway"])))
                if key == "player":
                    painter.setPen(QPen(QColor(_COLORS["unknown"]), 1.5))
                    painter.drawEllipse(QPointF(6, 6), 4.5, 4.5)
                else:
                    painter.setPen(QPen(QColor("#888888"), 0.5))
                    painter.drawRoundedRect(QRectF(1, 1, 10, 10), 2, 2)
            label = QLabel()
            label.setFixedSize(12, 12)
            label.setPixmap(square)
            legend.addWidget(label, i // 4, 2 * (i % 4))
            legend.addWidget(_label(text), i // 4, 2 * (i % 4) + 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(338)
        panel = QWidget()
        panel.setObjectName("form")
        scroll.setWidget(panel)
        body.addWidget(scroll, 1)
        right = QVBoxLayout(panel)
        right.setContentsMargins(0, 0, 9, 0)
        right.setSpacing(10)
        right.addWidget(_label(f"候选位置  ·  {len(project.choices)}", "group"))
        self.choices = _Choices(self)
        for i, plan in enumerate(project.choices):
            s = plan.stats
            score = f"{s['score']:.1f} 分" if "score" in s else "平地"
            text = (
                f"{i + 1}    朝{_ORIENTATION[plan.turns]}    高差 {s.get('relief', 0)} 格"
                f"    地基 {s.get('foundation', 0):,} 格    {score}"
            )
            button = QPushButton(text)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setAutoDefault(False)
            self.choices.addButton(button, i)
            right.addWidget(button)
        self.details = _label("", "secondary")
        self.details.setWordWrap(True)
        right.addWidget(self.details)
        self.breakdown = QCheckBox("查看评分扣减")
        right.addWidget(self.breakdown)
        self.penalties = _label("")
        self.penalties.setWordWrap(True)
        self.penalties.hide()
        self.breakdown.toggled.connect(self.penalties.setVisible)
        right.addWidget(self.penalties)
        right.addStretch()
        right.addWidget(_label("调整选址条件", "group"))
        filters = QHBoxLayout()
        self.rotation = QComboBox()
        self.rotation.setAccessibleName(language("建筑朝向", "Building orientation"))
        self.rotation.addItems(["自动朝向", "朝北 0°", "朝东 90°", "朝南 180°", "朝西 270°"])
        self.level = QComboBox()
        self.level.setAccessibleName(language("最大地形高差", "Maximum elevation change"))
        self.level.addItems(["默认高差 ≤ 28", "高差 ≤ 3", "高差 ≤ 8", "高差 ≤ 16"])
        self.no_cut = QCheckBox("禁止浅挖")
        configured = project.plan.stats.get("filters", {}) if project.plan else {}
        rotations = configured.get("rotations", ())
        if len(rotations) == 1:
            self.rotation.setCurrentIndex(rotations[0] // 90 + 1)
        self.limits = [28, 3, 8, 16]
        level = configured.get("max_relief", 28)
        if level not in self.limits:
            self.limits.append(level)
            self.level.addItem(f"高差 ≤ {level}")
        self.level.setCurrentIndex(self.limits.index(level))
        self.no_cut.setChecked(not configured.get("allow_cut", True))
        self.initial = self._filters()
        for field in (self.rotation, self.level):
            filters.addWidget(field, 1)
            field.currentIndexChanged.connect(self._action)
        right.addLayout(filters)
        right.addWidget(self.no_cut)
        self.no_cut.toggled.connect(self._action)
        for field in (self.rotation, self.level, self.no_cut):
            field.setEnabled(not project.activity and site.world.terrain == 2)

        footer = QHBoxLayout()
        root.addLayout(footer)
        self.hint = _label("")
        self.hint.setWordWrap(True)
        footer.addWidget(self.hint, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.apply = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.apply.setObjectName("primary")
        self.apply.setEnabled(not project.activity)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        footer.addWidget(buttons)
        self.choices.idClicked.connect(self.show_plan)
        if project.choices:
            self.choices.setCurrentIndex(
                next((i for i, p in enumerate(project.choices) if p is project.plan), 0)
            )
        else:
            self.show_plan(-1)
        self._action()

    def _zoom(self, enabled: bool) -> None:
        self.map.zoom = enabled
        self.map.update()

    def _action(self) -> None:
        recompute = bool(self.preferences()) or not self.project.choices
        self.apply.setText("重新勘测" if recompute else "采用场地")
        if self.project.activity:
            self.hint.setText("此计划已有施工记录，仅可查看。")
        elif recompute:
            self.hint.setText("按所选条件重新勘测和选址。请重新审核新计划。")
        else:
            self.hint.setText("采用后更新三维预览。施工前仍需单独授权。")

    def _filters(self) -> dict:
        result = {}
        if rotation := self.rotation.currentIndex():
            result["rotations"] = ((rotation - 1) * 90,)
        if level := self.level.currentIndex():
            result["max_relief"] = self.limits[level]
        if self.no_cut.isChecked():
            result["allow_cut"] = False
        return result

    def preferences(self) -> dict:
        current = self._filters()
        if current == self.initial:
            return {}
        # An explicit reset must also request a new survey, even with all defaults.
        return current or {"rotations": (0, 90, 180, 270)}

    def show_plan(self, index: int) -> None:
        plan = self.project.choices[index] if index >= 0 else None
        self.map.image = self.layers[index] if plan else self.base
        self.map.plan = plan
        self.map.update()
        if not plan:
            self.details.setText(self.project.message or "没有可用场地，请重新勘测。")
            self.breakdown.hide()
            return
        s = plan.stats
        x, y, z = plan.origin
        entry = "入口前留空两格" if s.get("open_entry") else "仅衔接建筑外侧"
        method = "承台支撑" if s.get("cap_columns") else "逐列补齐"
        if not s.get("foundation"):
            method = "无需填筑"
        self.details.setText(
            f"起点  X {x}   Y {y}   Z {z}    ·    朝{_ORIENTATION[plan.turns]} {plan.turns * 90}°\n"
            f"占地 {s.get('footprint', len(plan.ground)):,} 列   ·   {method}\n"
            f"浅挖 {s.get('cut', 0)} 格   ·   替换覆盖层 {s.get('clearance', 0):,} 格\n"
            f"通路新增 {s.get('path', 0)} 格   ·   {entry}"
        )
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
        terms = s.get("penalties", {})
        self.breakdown.setVisible(bool(terms))
        detail = "    ".join(f"{names.get(k, k)}\u00a0{v:g}" for k, v in terms.items() if v)
        self.penalties.setText("满分 100    " + (detail or "无扣减"))
