"""Native offscreen voxel renderer. No active documents, web engine or game transport."""

import asyncio
import math
from collections import defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from companion.architect.atelier import selection
from companion.architect.blueprint import PALETTE, Blueprint
from companion.architect.site import Plan

from .appearance import DARK, LIGHT
from .i18n import language
from .worker import ControllerWorker

TERRAIN = {
    "dirt": "937058",
    "grass_block": "7b995e",
    "sand": "ddc787",
    "water": "5386ab",
    "snow_block": "e3eaf5",
    "gravel": "979387",
    "podzol": "795d44",
    "deepslate_brick": "45464a",
}


@dataclass(frozen=True)
class Camera:
    yaw: float = 0.55
    pitch: float = 0.32
    zoom: float = 1.0
    pan: tuple[float, float] = (0.0, 0.0)
    night: bool = False
    layer: int = -1
    cut: bool = False
    floor: bool = False
    terrain: bool = False
    changes: bool = False
    relief: bool = False
    bounds: bool = False
    focus: str = ""
    dark: bool = False


@lru_cache(maxsize=4096)
def _color(block: str) -> QColor:
    """Approximate known material families. Never alter the palette stored in the plan."""
    name = block.split("[")[0]
    if name.startswith("#"):
        return QColor(name)
    if name.endswith(("_slab", "_stairs", "_wall", "_pane", "_fence")):
        name = name.rsplit("_", 1)[0]
    if name.endswith("_stained_glass"):
        name = name.removesuffix("_stained_glass") + "_concrete"
    name = {
        "quartz": "quartz_block",
        "brick": "bricks",
        "stone_brick": "stone_bricks",
        "oak": "oak_planks",
        "spruce": "spruce_planks",
        "dark_oak": "dark_oak_planks",
        "iron_bars": "iron_block",
    }.get(name, name)
    return QColor("#" + TERRAIN.get(name, PALETTE.get(name, "8b8991")))


@lru_cache(maxsize=4096)
def _paint(block: str, axis: int, night: bool):
    name = block.split("[")[0]
    color = _color(name)
    luminous = name in ("sea_lantern", "glowstone", "shroomlight")
    shade = (139, 96, 112)[axis]
    if night:
        shade = 75 if luminous else shade + 82
    fill = color.darker(shade)
    return fill, QPen(fill.darker(106), 0.64)


@lru_cache(maxsize=4096)
def _relief_paint(block: str, shade: int, night: bool) -> tuple[QColor, QPen]:
    name = block.split("[")[0]
    color = _color(name)
    if name in ("sea_lantern", "glowstone", "shroomlight") or name.startswith("#"):
        return color, QPen(color, 0.64)
    # Warm key light, cool sky fill. No texture or changes to the actual block palette.
    amount = shade / 100
    cool = max(0, 1 - amount)
    scale = (amount - cool * 0.10, amount, amount + cool * 0.23)
    if night:
        scale = (amount * 0.39, amount * 0.50, amount * 0.68)
    fill = QColor(*(max(0, min(255, round(v * k))) for v, k in zip(color.getRgb(), scale)))
    return fill, QPen(fill, 0.72)


def _lit_faces(cells: dict, signs: tuple) -> list:
    """Project onto a diagonal light grid and shade exposed edges inside recesses."""
    # Light from upper left in a head-on view. Reverse the rig for the rear elevation.
    light_z = signs[2] or -1
    peaks = {}
    for x, y, z in cells:
        key = x + y, z - light_z * y
        if y > peaks.get(key, -math.inf):
            peaks[key] = y

    faces = []
    styles = {}
    # At exactly axial views only the closest exposed face on each ray is visible.
    axial = signs.count(0) == 2
    for axis, sign in enumerate(signs):
        if not sign:
            continue
        i, j, k = (sign, 0, 0) if axis == 0 else (0, sign, 0) if axis == 1 else (0, 0, sign)
        directly_lit = sign == (-1, 1, light_z)[axis]
        lit = (84, 111, 98)[axis]
        dim = (66, 75 if sign > 0 else 51, 69)[axis]
        nearest = {}
        for (x, y, z), material in cells.items():
            a, b, c = x + i, y + j, z + k
            if (a, b, c) in cells:
                continue
            # Along a face-centre ray each step straddles two diagonal columns.
            shadow = (
                not directly_lit
                or peaks[x + y, z - light_z * y] > y
                or peaks.get((a + b, c - light_z * b), b) > b
            )
            # Count blocks outside the face that hide the sky along its four edges.
            ao = 0
            if i == 0:
                ao += ((a - 1, b, c) in cells) + ((a + 1, b, c) in cells)
            if j == 0:
                ao += ((a, b - 1, c) in cells) + ((a, b + 1, c) in cells)
            if k == 0:
                ao += ((a, b, c - 1) in cells) + ((a, b, c + 1) in cells)
            shade = (dim if shadow else lit) - min(28, ao * 10)
            # Reuse the voxel's integer coordinates and one style per material/shade.
            # The shared half-cell offset is applied once in projection below.
            key = material, shade
            face = (x, y, z, axis, 1, 1, styles.setdefault(key, key))
            if axial:
                ray = ((y, z), (x, z), (x, y))[axis]
                prior = nearest.get(ray)
                if prior is None or (face[axis] - prior[axis]) * sign > 0:
                    nearest[ray] = face
            else:
                faces.append(face)
        if axial:
            faces.extend(nearest.values())
    return faces


class Scene:
    """Collapse adjacent exposed faces in a plane, retaining material and depth boundaries."""

    def __init__(
        self,
        bp: Blueprint,
        plan: Plan | None = None,
        previous: Blueprint | None = None,
        *,
        survey=None,
        original=None,
    ):
        self.bp = bp
        self.original = original or bp
        self.survey = survey
        self.plan = plan
        self.previous = previous
        self.meta = {}
        self.cache = None
        self.faces = []
        self.depth = None
        self.ordered = []

    def size(self, changes: bool) -> tuple[int, int, int]:
        if changes and self.previous:
            # Diff cells are local to the two unplaced designs, including removed wings.
            return tuple(map(max, self.original.size, self.previous.size))
        return self.bp.size

    def _highlight(self, cells: dict, cam: Camera) -> None:
        if self.meta.get("parts"):
            points = selection(self.original, self.meta, cam.focus)
        else:
            # Recipes describe the bounds of an instance, not cell ownership.
            lo, hi = self.meta["assembly"]["components"][cam.focus]["first"]
            points = (
                p
                for p in self.original.blocks
                if all(a <= v <= b for a, v, b in zip(lo, p, hi, strict=True))
            )
        w, _, d = self.original.size
        x0, y0, z0 = (0, 0, 0)
        turns = 0
        if self.plan:
            x0, y0, z0 = (a - b for a, b in zip(self.plan.origin, self.plan.bounds))
            turns = self.plan.turns
        accent = (DARK if cam.dark or cam.night else LIGHT)["accent"]
        for x, y, z in points:
            x, z = ((x, z), (d - 1 - z, x), (w - 1 - x, d - 1 - z), (z, w - 1 - x))[turns]
            p = x + x0, y + y0, z + z0
            if p in cells:
                cells[p] = accent

    def surface(self, cam: Camera, signs: tuple):
        highlight = (cam.focus, cam.dark or cam.night) if cam.focus and not cam.changes else None
        key = (
            cam.layer,
            cam.cut,
            cam.floor,
            cam.terrain,
            cam.changes,
            cam.relief,
            signs,
            highlight,
        )
        if key == self.cache:
            return self.faces
        self.depth = self.cache = None
        self.faces = []
        self.ordered = []
        w, _, d = self.size(cam.changes)
        source = self.original if cam.changes and self.previous else self.bp
        cells = {p: b for p, b in source.blocks.items() if b != "air"}
        if cam.changes and self.previous:
            for p, (a, b) in self.previous.diff(self.original).items():
                if a in (None, "air") and b in (None, "air"):
                    continue
                cells[p] = (
                    "#ff7257"
                    if b in (None, "air")
                    else "#20bf90"
                    if a in (None, "air")
                    else "#ffbd4f"
                )
        if highlight:
            self._highlight(cells, cam)
        if cam.terrain and self.plan and not cam.changes:
            a, b, c, u, _, v = self.plan.bounds
            if self.survey:
                for (x, z), col in self.survey.columns.items():
                    if a - 5 <= x <= u + 5 and c - 5 <= z <= v + 5:
                        color = {
                            "water": "#387eaf",
                            "tree": "#2d6047",
                            "road": "#ab7950",
                            "ground": "#7d9858",
                            "cover": "#86a866",
                        }.get(col.status, "#bc4365")
                        top = (
                            col.surface_y
                            if col.status in ("tree", "water", "protected", "block_entity")
                            else col.y
                        )
                        y = col.y if top is None else top
                        cells.setdefault((x - a, y - b, z - c), color)
            for (x, y, z), material in self.plan.ground.items():
                cells.setdefault((x - a, y - b, z - c), material)
        if cam.layer >= 0:
            cells = {
                p: b
                for p, b in cells.items()
                if p[1] == cam.layer or (not cam.floor and p[1] < cam.layer)
            }
        if cam.cut:
            turns = self.plan.turns if self.plan and not cam.changes else 0
            axis = 0 if turns % 2 else 2
            offset, extent = 0, (w if axis == 0 else d)
            if self.plan and not cam.changes:
                offset = self.plan.origin[axis] - self.plan.bounds[axis]
                extent = self.original.size[2]
            reverse = turns in (1, 2)
            pivot = offset + (extent - 1) / 2
            cells = {
                p: b
                for p, b in cells.items()
                if (p[axis] <= pivot if reverse else p[axis] >= pivot)
            }
        if cam.relief:
            faces = _lit_faces(cells, signs)
            self.cache, self.faces = key, faces
            return faces
        faces = []
        for axis, sign in enumerate(signs):
            if not sign:
                continue
            u, v = (axis + 1) % 3, (axis + 2) % 3
            direction = [0, 0, 0]
            direction[axis] = sign
            i, j, k = direction
            planes = defaultdict(dict)
            for p, material in cells.items():
                if (p[0] + i, p[1] + j, p[2] + k) not in cells:
                    planes[p[axis]][p[u], p[v]] = material
            for level, plane in planes.items():
                for x, y in sorted(plane):
                    name = plane.pop((x, y), None)
                    if not name:
                        continue
                    a, b = 1, 1
                    while a < 12 and plane.get((x + a, y)) == name:
                        del plane[x + a, y]
                        a += 1
                    while b < 12 and all(plane.get((xx, y + b)) == name for xx in range(x, x + a)):
                        for xx in range(x, x + a):
                            del plane[xx, y + b]
                        b += 1
                    pos = [0.0, 0.0, 0.0]
                    pos[axis] = level + int(sign > 0)
                    pos[u], pos[v] = x + a / 2, y + b / 2
                    faces.append((*pos, axis, a, b, name))
        self.cache, self.faces = key, faces
        return faces

    def render(self, width: int, height: int, cam: Camera) -> QImage:
        s, c = math.sin(cam.yaw), math.cos(cam.yaw)
        t, r = math.sin(cam.pitch), math.cos(cam.pitch)
        depth = (s * r, t, -c * r)
        signs = tuple(0 if abs(n) < 1e-6 else 1 if n > 0 else -1 for n in depth)
        faces = self.surface(cam, signs)
        w, h, d = self.size(cam.changes)
        right = (c, 0, s)
        down = (s * t, -r, -c * t)
        hh = 1 if cam.floor else h
        fit = min(
            width / (abs(c) * w + abs(s) * d + 0.01),
            height / (abs(s * t) * w + abs(c * t) * d + hh * r + 0.01),
        )
        unit = fit * 0.84 * cam.zoom
        dx, dy = [tuple(q * unit for q in axis) for axis in (right, down)]
        x0 = width * (0.5 + cam.pan[0]) - (w * dx[0] + d * dx[2]) / 2
        cy = cam.layer + 0.5 if cam.floor else h / 2
        y0 = height * (0.5 + cam.pan[1]) - (w * dy[0] + d * dy[2]) / 2 - cy * dy[1]

        def screen(x, y, z):
            return QPointF(x0 + x * dx[0] + z * dx[2], y0 + x * dy[0] + y * dy[1] + z * dy[2])

        img = QImage(width, height, QImage.Format.Format_RGB32)
        painter = QPainter(img)
        try:
            gradient = QLinearGradient(0, 0, 0, height)
            colors = DARK if cam.dark or cam.night else LIGHT
            gradient.setColorAt(0, QColor("#101725" if cam.night else colors["rail"]))
            gradient.setColorAt(1, QColor("#233748" if cam.night else colors["selected"]))
            painter.fillRect(img.rect(), gradient)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not cam.relief:
                painter.setPen(QPen(QColor(120, 150, 167, 53), 1))
                step = max(1, round(22 / unit))
                span = 4 * max(w, h, d)
                for i in range(-span, span + 1, step):
                    painter.drawLine(screen(i, 0, -span), screen(i, 0, span))
                    painter.drawLine(screen(-span, 0, i), screen(span, 0, i))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(31, 58, 80, 30))
                painter.drawPolygon(
                    QPolygonF([screen(x, 0, z) for x, z in ((0, 0), (w, 0), (w, d), (0, d))])
                )
            if depth != self.depth:
                a, b, f = depth
                self.ordered = sorted(faces, key=lambda p: p[0] * a + p[1] * b + p[2] * f)
                self.depth = depth
            edges = {}
            # Zoom, pan, lighting and viewport resizes leave the depth order intact.
            if cam.relief:
                offsets = [
                    ((sum(dx) + sign * dx[i]) / 2, (sum(dy) + sign * dy[i]) / 2)
                    for i, sign in enumerate(signs)
                ]
            pad = (2 if cam.relief else 12) * unit + 1
            style = None
            for x, y, z, axis, m, n, name in self.ordered:
                xx = x0 + x * dx[0] + z * dx[2]
                yy = y0 + x * dy[0] + y * dy[1] + z * dy[2]
                if xx < -pad or yy < -pad or xx > width + pad or yy > height + pad:
                    continue
                shape = axis, m, n
                if shape not in edges:
                    u, v = (axis + 1) % 3, (axis + 2) % 3
                    edges[shape] = QPolygonF(
                        [
                            QPointF(i * m * dx[u] + j * n * dx[v], i * m * dy[u] + j * n * dy[v])
                            for i, j in ((-0.5, -0.5), (-0.5, 0.5), (0.5, 0.5), (0.5, -0.5))
                        ]
                    )
                if cam.relief:
                    ox, oy = offsets[axis]
                    xx += ox
                    yy += oy
                    current = name
                else:
                    current = (name, axis)
                if current != style:
                    style = current
                    brush, pen = (
                        _relief_paint(*name, cam.night)
                        if cam.relief
                        else _paint(name, axis, cam.night)
                    )
                    painter.setPen(pen)
                    painter.setBrush(brush)
                painter.drawConvexPolygon(edges[shape].translated(xx, yy))
            if cam.bounds:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(colors["secondary"]), 1.2, Qt.PenStyle.DashLine))
                turns = self.plan.turns if self.plan and not cam.changes else 0
                corners = [(0, 0), (w, 0), (w, d), (0, d)]
                for y in (0, h):
                    painter.drawPolygon(QPolygonF([screen(x, y, z) for x, z in corners]))
                for x, z in corners:
                    painter.drawLine(screen(x, 0, z), screen(x, h, z))
                painter.setPen(QPen(QColor(colors["accent"]), 3))
                x, z = corners[turns]
                u, v = corners[(turns + 1) % 4]
                painter.drawLine(screen(x, 0, z), screen(u, 0, v))
        finally:
            painter.end()
        return img


class Viewport(QWidget):
    """One worker request at a time. Reproject the last frame while panning and zooming."""

    resetRequested = Signal()

    def __init__(self, worker: ControllerWorker):
        super().__init__()
        self.worker = worker
        self.setMinimumSize(220, 165)
        self.setObjectName("stage")
        self.setAccessibleName(language("三维蓝图", "3D blueprint"))
        self.setToolTip(
            language(
                "拖动旋转，右键或按住 Shift 拖动平移，滚轮缩放，双击复位。\n"
                "楼梯、台阶与玻璃等按实体方格示意，精确形态请在游戏内核对。",
                "Drag to rotate, Shift-drag to pan, wheel to zoom, double-click to reset.\n"
                "Stairs, slabs and glass use solid cells. Check exact shapes in the game.",
            )
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.camera = Camera()
        self.scene = self.frame = self.displayed = None
        self.last = None
        self.rotating = False
        self.dirty = self.failed = False
        self.job = self.pending = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.setInterval(24)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    @property
    def ready(self) -> bool:
        return bool(self.frame and not (self.job or self.dirty or self.rotating or self.failed))

    def clear(self) -> None:
        self.scene = self.frame = self.displayed = self.last = None
        self.rotating = self.failed = self.dirty = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if not self.job:
            self.timer.stop()
        self.update()

    def show_scene(self, scene: Scene) -> None:
        self.clear()
        self.scene = scene
        self.reset()

    def reset(self) -> None:
        self.camera = Camera(relief=self.camera.relief, dark=self.camera.dark)
        self.change()

    def change(self, **kwargs) -> None:
        self.camera = replace(self.camera, **kwargs)
        if self.scene is not None:
            self.failed = False
            self.dirty = True
            if not self.timer.isActive():
                self.timer.start()
        self.update()

    def _request(self):
        longest = max(self.width(), self.height(), 1)
        cam = self.camera
        scale = min(2.0, self.devicePixelRatioF(), 2048 / longest)
        # Use the existing merged surface of the same blueprint while dragging.
        # The final render is always full-resolution with the requested lighting.
        if self.rotating and self.scene and len(self.scene.bp.blocks) > 30_000:
            scale = min(scale, 960 / longest)
            cam = replace(cam, relief=False)
        return (
            self.scene,
            max(1, round(self.width() * scale)),
            max(1, round(self.height() * scale)),
            cam,
        )

    def refresh(self) -> None:
        request = self._request()
        if self.job is not None:
            if not self.job.done():
                return
            task, pending = self.job, self.pending
            self.job = self.pending = None
            current = request == pending
            if current and (task.cancelled() or task.exception()):
                self.frame = self.displayed = None
                self.failed = True
                self.dirty = False
                self.update()
            elif current or (
                self.rotating
                and pending[0] is self.scene
                and not task.cancelled()
                and not task.exception()
                and replace(pending[3], yaw=request[3].yaw, pitch=request[3].pitch) == request[3]
            ):
                self.frame = task.result()
                self.displayed = pending
                self.update()
        if not self.dirty or not self.scene or self.displayed == request:
            self.dirty = False
            self.timer.stop()
            self.update()
            return
        self.pending = request
        self.job = self.worker.submit(asyncio.to_thread, self.scene.render, *request[1:])
        self.dirty = False

    def resizeEvent(self, event):
        self.change()

    def event(self, event: QEvent) -> bool:
        # Screen changes may alter the physical pixel ratio without resizing in points.
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, "timer"):
            self.change()
        return super().event(event)

    def mouseDoubleClickEvent(self, event):
        self.reset()
        self.resetRequested.emit()

    def mousePressEvent(self, event):
        self.last = event.position()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, event):
        self.last = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self.rotating:
            self.rotating = False
            self.change()

    def mouseMoveEvent(self, event):
        if self.last is None or not event.buttons() or not self.scene:
            return
        dist = event.position() - self.last
        self.last = event.position()
        cam = self.camera
        self.rotating = bool(
            event.buttons() & Qt.MouseButton.LeftButton
            and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        if self.rotating:
            self.change(
                yaw=cam.yaw + dist.x() * 0.01,
                pitch=max(-math.pi / 2, min(math.pi / 2, cam.pitch + dist.y() * 0.01)),
            )
        else:
            self.change(
                pan=(cam.pan[0] + dist.x() / self.width(), cam.pan[1] + dist.y() / self.height())
            )

    def zoom(self, factor: float, at: QPointF | None = None) -> None:
        if not self.scene:
            return
        cam = self.camera
        scale = max(0.25, min(15, cam.zoom * factor))
        ax = at.x() / self.width() - 0.5 if at else 0
        ay = at.y() / self.height() - 0.5 if at else 0
        ratio = scale / cam.zoom
        self.change(
            zoom=scale, pan=(ax + (cam.pan[0] - ax) * ratio, ay + (cam.pan[1] - ay) * ratio)
        )

    def wheelEvent(self, event):
        if not self.scene:
            event.ignore()
            return
        ticks = event.angleDelta().y() / 120 or event.pixelDelta().y() / 100
        self.zoom(1.12 ** max(-24, min(24, ticks)), event.position())
        event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
            self.zoom(0.8 if event.key() == Qt.Key.Key_Minus else 1.25)
        elif event.key() in (Qt.Key.Key_0, Qt.Key.Key_Home):
            self.reset()
            self.resetRequested.emit()
        else:
            super().keyPressEvent(event)

    def _draw_frame(self, painter: QPainter, rect: QRectF) -> None:
        target = QRectF(rect)
        cam = self.camera
        if self.displayed:
            prior = self.displayed[3]
            scale = cam.zoom / prior.zoom
            if scale != 1 or cam.pan != prior.pan:
                target.setWidth(rect.width() * scale)
                target.setHeight(rect.height() * scale)
                target.moveTopLeft(
                    QPointF(
                        rect.width() * (0.5 + cam.pan[0] - scale * (0.5 + prior.pan[0])),
                        rect.height() * (0.5 + cam.pan[1] - scale * (0.5 + prior.pan[1])),
                    )
                )
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self.frame)

    def _caption(self, painter: QPainter, colors: dict, message: str, *, bottom=False) -> None:
        font = painter.font()
        font.setPixelSize(12)
        painter.setFont(font)
        fm = painter.fontMetrics()
        message = fm.elidedText(message, Qt.TextElideMode.ElideRight, self.width() - 40)
        rect = QRectF(
            10, self.height() - 35 if bottom else 10, fm.horizontalAdvance(message) + 18, 25
        )
        backdrop = QColor(colors["bg"])
        backdrop.setAlpha(212)
        painter.setBrush(backdrop)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 7, 7)
        painter.setPen(QColor(colors["secondary"]))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, message)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            rect = QRectF(self.rect())
            cam = self.camera
            colors = DARK if cam.dark or cam.night else LIGHT
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(rect, 14, 14)
            painter.setClipPath(path)
            painter.fillRect(rect, QColor(colors["rail"]))
            if self.frame:
                self._draw_frame(painter, rect)
                if not self.ready:
                    self._caption(painter, colors, language("正在更新视图…", "Updating view…"))
                elif cam.changes:
                    self._caption(
                        painter,
                        colors,
                        language(
                            "绿色新增 · 橙色替换 · 红色移除",
                            "Green added · Amber replaced · Red removed",
                        ),
                    )
                elif cam.focus:
                    title = (
                        language("构件", "Part")
                        if self.scene.meta.get("parts")
                        else language("首个实例范围", "First instance bounds")
                    )
                    self._caption(painter, colors, f"{title}  ·  {cam.focus}")
                elif cam.bounds:
                    self._caption(
                        painter,
                        colors,
                        language("虚线为边界，实线为正面", "Dashed bounds · Solid front edge"),
                    )
                labels = []
                if self.scene and self.scene.plan and not cam.changes:
                    labels.append(language("正面", "Front") + f" {self.scene.plan.turns * 90}°")
                if abs(cam.zoom - 1) > 0.005:
                    labels.append(f"{cam.zoom:.0%}")
                if labels:
                    self._caption(painter, colors, "  ·  ".join(labels), bottom=True)
            else:
                painter.setPen(QColor(colors["secondary"]))
                if self.failed:
                    message = language("预览失败，请复位重试", "Preview failed. Reset to retry.")
                elif self.scene:
                    message = language("正在计算可见表面…", "Computing visible faces…")
                else:
                    message = language("在此查看三维蓝图", "Your 3D blueprint will appear here")
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, message)
        finally:
            painter.end()
