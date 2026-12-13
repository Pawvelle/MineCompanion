"""Terrain and placement rasters are built in the worker. Qt draws only the live markers."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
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

from .architect_text import message
from .choice import ChoiceBox
from .i18n import is_english, language

_COLORS = {
    "tree": "#285449",
    "water": "#479fd8",
    "blocked": "#be5767",
    "unknown": "#252932",
    "footprint": "#ffe796",
    "foundation": "#e79c46",
    "walkway": "#faf9f4",
}


def _direction(turns: int) -> str:
    return (
        ("North", "East", "South", "West")[turns]
        if is_english()
        else ("北", "东", "南", "西")[turns]
    )


def changes(plan: Plan) -> str:
    s = plan.stats
    foundation = s.get("foundation", len(plan.foundation))
    path = s.get("path", len(plan.approach))
    removals = len(plan.foundation) + len(plan.approach) - foundation - path
    if is_english():
        relief = s.get("relief", 0)
        unit = "block" if relief == 1 else "blocks"
        return (
            f"Facing {_direction(plan.turns)} ({plan.turns * 90}°) · Relief {relief} {unit}\n"
            f"Foundation {foundation:,} · Entrance {path:,} · Extra removals {removals:,}\n"
            f"Replacements {len(plan.originals):,} (including {s.get('cut', 0):,} excavated)\n"
            f"Protected columns in survey · {s.get('protected', 0):,}"
        )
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
        self.setWindowTitle(language("地形与候选场地", "Terrain and candidate sites"))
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
        title.addWidget(_label(language("场地对比", "Compare sites"), "title"))
        title.addStretch()
        title.addWidget(
            _label(
                language(
                    "勘测半径 {} 格    已知 {:,} 列    未知 {:,} 列",
                    "Survey radius {} blocks    {:,} known columns    {:,} unknown",
                ).format(site.radius, stats["known"], stats["unknown"])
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
        head.addWidget(
            _label(
                language(
                    "北向上  ·  高度 {} – {}  ·  浅色为高地",
                    "North up · Y {}–{} · Lighter is higher",
                ).format(lo, hi),
                "secondary",
            )
        )
        head.addStretch()
        self.zoom = QCheckBox(language("局部放大", "Zoom in"))
        self.zoom.setEnabled(bool(project.choices))
        self.zoom.toggled.connect(self._zoom)
        head.addWidget(self.zoom)
        left.addWidget(self.map, 1)
        legend = QGridLayout()
        legend.setHorizontalSpacing(6)
        legend.setVerticalSpacing(6)
        left.addLayout(legend)
        entries = (
            ("Trees", "Water", "Blocked", "Unknown", "Footprint", "Foundation", "Path", "Player")
            if is_english()
            else ("树木", "水域", "禁建", "未知", "占地", "地基", "通路", "玩家")
        )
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
        right.addWidget(
            _label(
                language("候选位置  ·  {}", "Sites  ·  {}").format(len(project.choices)),
                "group",
            )
        )
        self.choices = _Choices(self)
        for i, plan in enumerate(project.choices):
            s = plan.stats
            score = (
                language("{:.1f} 分", "{:.1f} pts").format(s["score"])
                if "score" in s
                else language("平地", "Flat")
            )
            text = language(
                "{}    朝{}    高差 {} 格    地基 {:,} 格    {}",
                "{}   {}   Relief {}   Foundation {:,}   {}",
            ).format(
                i + 1, _direction(plan.turns), s.get("relief", 0), s.get("foundation", 0), score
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
        self.breakdown = QCheckBox(language("查看评分扣减", "Show score deductions"))
        right.addWidget(self.breakdown)
        self.penalties = _label("")
        self.penalties.setWordWrap(True)
        self.penalties.hide()
        self.breakdown.toggled.connect(self.penalties.setVisible)
        right.addWidget(self.penalties)
        right.addStretch()
        right.addWidget(_label(language("调整选址条件", "Site preferences"), "group"))
        filters = QHBoxLayout()
        self.rotation = ChoiceBox()
        self.rotation.setAccessibleName(language("建筑朝向", "Building orientation"))
        self.rotation.addItem(language("自动朝向", "Auto orientation"))
        for turns in range(4):
            self.rotation.addItem(
                language("朝{} {}°", "{} {}°").format(_direction(turns), turns * 90)
            )
        self.level = ChoiceBox()
        self.level.setAccessibleName(language("最大地形高差", "Maximum elevation change"))
        self.limits = [28, 3, 8, 16]
        for limit in self.limits:
            self.level.addItem(
                language("默认高差 ≤ 28", "Relief ≤ 28 (default)")
                if limit == 28
                else language("高差 ≤ {}", "Relief ≤ {}").format(limit)
            )
        self.level.setToolTip(self.level.accessibleName())
        self.no_cut = QCheckBox(language("禁止浅挖", "No excavation"))
        configured = project.plan.stats.get("filters", {}) if project.plan else {}
        rotations = configured.get("rotations", ())
        if len(rotations) == 1:
            self.rotation.setCurrentIndex(rotations[0] // 90 + 1)
        level = configured.get("max_relief", 28)
        if level not in self.limits:
            self.limits.append(level)
            self.level.addItem(language("高差 ≤ {}", "Relief ≤ {}").format(level))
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
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(language("取消", "Cancel"))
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
        self.apply.setText(
            language("重新勘测", "Survey again") if recompute else language("采用场地", "Use site")
        )
        if self.project.activity:
            self.hint.setText(
                language(
                    "此计划已有施工记录，仅可查看。",
                    "View only. This plan already has a build record.",
                )
            )
        elif recompute:
            self.hint.setText(
                language(
                    "按所选条件重新勘测和选址。请重新审核新计划。",
                    "Survey again with these preferences, then review the new plan.",
                )
            )
        else:
            self.hint.setText(
                language(
                    "采用后更新三维预览。施工前仍需单独授权。",
                    "Updates the 3D preview. Building requires separate approval.",
                )
            )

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
            self.details.setText(
                message(self.project.message)
                if self.project.message
                else language("没有可用场地，请重新勘测。", "No suitable sites. Survey again.")
            )
            self.breakdown.hide()
            return
        s = plan.stats
        x, y, z = plan.origin
        entry = (
            language("入口前留空两格", "Two blocks of headroom")
            if s.get("open_entry")
            else language("仅衔接建筑外侧", "Exterior access only")
        )
        method = (
            language("承台支撑", "Piers and caps")
            if s.get("cap_columns")
            else language("逐列补齐", "Column fill")
        )
        if not s.get("foundation"):
            method = language("无需填筑", "No fill needed")
        self.details.setText(
            language(
                "起点  X {}   Y {}   Z {}    ·    朝{} {}°\n"
                "占地 {:,} 列   ·   {}\n"
                "浅挖 {} 格   ·   替换覆盖层 {:,} 格\n"
                "通路新增 {} 格   ·   {}",
                "Origin   X {}   Y {}   Z {}   ·   {} {}°\n"
                "Footprint {:,} columns   ·   {}\n"
                "Excavated {}   ·   Ground cover replaced {:,}\n"
                "Path blocks added {}   ·   {}",
            ).format(
                x,
                y,
                z,
                _direction(plan.turns),
                plan.turns * 90,
                s.get("footprint", len(plan.ground)),
                method,
                s.get("cut", 0),
                s.get("clearance", 0),
                s.get("path", 0),
                entry,
            )
        )
        names = dict(
            relief=language("起伏", "Relief"),
            slope=language("坡度", "Slope"),
            fill=language("填筑", "Fill"),
            cut=language("浅挖", "Excavation"),
            cover=language("植被", "Vegetation"),
            path=language("通路", "Path"),
            distance=language("距离", "Distance"),
            sightline=language("视线", "Sightline"),
        )
        terms = s.get("penalties", {})
        self.breakdown.setVisible(bool(terms))
        detail = "    ".join(f"{names.get(k, k)}\u00a0{v:g}" for k, v in terms.items() if v)
        self.penalties.setText(
            language("满分 100    ", "Out of 100    ")
            + (detail or language("无扣减", "No deductions"))
        )
