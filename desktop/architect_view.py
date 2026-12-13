"""Native offscreen voxel renderer. No active documents, web engine or game transport."""

import asyncio
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from companion.architect.blueprint import PALETTE, Blueprint
from companion.architect.site import Plan

from .worker import ControllerWorker

TERRAIN = {
    "dirt": "937058",
    "grass_block": "7b995e",
    "sand": "ddc787",
    "water": "5386ab",
    "snow_block": "e3eaf5",
    "gravel": "979387",
    "podzol": "795d44",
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


@lru_cache(maxsize=4096)
def _paint(block: str, axis: int, night: bool):
    name = block.split("[")[0]
    rgb = TERRAIN.get(name, PALETTE.get(name, "8b8991"))
    if name.startswith("#"):
        rgb = name[1:]
    color = QColor("#" + rgb)
    luminous = name in ("sea_lantern", "glowstone", "shroomlight")
    shade = (139, 96, 112)[axis]
    if night:
        shade = 75 if luminous else shade + 82
    fill = color.darker(shade)
    return fill, QPen(fill.darker(106), 0.64)


@lru_cache(maxsize=4096)
def _relief_paint(block: str, shade: int, night: bool) -> tuple[QColor, QPen]:
    name = block.split("[")[0]
    rgb = name[1:] if name.startswith("#") else TERRAIN.get(name, PALETTE.get(name, "8b8991"))
    color = QColor("#" + rgb)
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
    for axis, sign in enumerate(signs):
        if not sign:
            continue
        i, j, k = (sign, 0, 0) if axis == 0 else (0, sign, 0) if axis == 1 else (0, 0, sign)
        directly_lit = sign == (-1, 1, light_z)[axis]
        lit = (84, 111, 98)[axis]
        dim = (66, 75 if sign > 0 else 51, 69)[axis]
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
            # Unit faces sorted by voxel centre keep near edges in front of far wall panels.
            faces.append((x + 0.5, y + 0.5, z + 0.5, axis, 1, 1, (material, shade)))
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
        self.cache = None
        self.faces = []

    def surface(self, cam: Camera, signs: tuple):
        key = (cam.layer, cam.cut, cam.floor, cam.terrain, cam.changes, cam.relief, signs)
        if key == self.cache:
            return self.faces
        w, h, d = self.bp.size
        cells = {p: b for p, b in self.bp.blocks.items() if b != "air"}
        if cam.changes and self.previous:
            cells = {p: b for p, b in self.original.blocks.items() if b != "air"}
            for p, (a, b) in self.previous.diff(self.original).items():
                cells[p] = "#ff7257" if b is None else "#20bf90" if a is None else "#ffbd4f"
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
                        cells.setdefault((x - a, (top or col.y) - b, z - c), color)
            for (x, y, z), material in self.plan.ground.items():
                cells.setdefault((x - a, y - b, z - c), material)
        if cam.layer >= 0:
            cells = {
                p: b
                for p, b in cells.items()
                if p[1] == cam.layer or (not cam.floor and p[1] < cam.layer)
            }
        if cam.cut:
            cells = {p: b for p, b in cells.items() if p[2] >= d // 2}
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
        w, h, d = self.bp.size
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
            gradient.setColorAt(0, QColor("#101725" if cam.night else "#d9e6ed"))
            gradient.setColorAt(1, QColor("#233748" if cam.night else "#f6f4ed"))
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
            a, b, f = depth
            edges = {}
            for x, y, z, axis, m, n, name in sorted(
                faces, key=lambda p: p[0] * a + p[1] * b + p[2] * f
            ):
                xx = x0 + x * dx[0] + z * dx[2]
                yy = y0 + x * dy[0] + y * dy[1] + z * dy[2]
                if (
                    xx < -12 * unit
                    or yy < -12 * unit
                    or xx > width + 12 * unit
                    or yy > height + 12 * unit
                ):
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
                    xx += 0.5 * signs[axis] * dx[axis]
                    yy += 0.5 * signs[axis] * dy[axis]
                    brush, pen = _relief_paint(*name, cam.night)
                else:
                    brush, pen = _paint(name, axis, cam.night)
                painter.setPen(pen)
                painter.setBrush(brush)
                painter.drawConvexPolygon(edges[shape].translated(xx, yy))
        finally:
            painter.end()
        return img


class Viewport(QWidget):
    def __init__(self, worker: ControllerWorker):
        super().__init__()
        self.worker = worker
        self.setMinimumSize(220, 165)
        self.setObjectName("stage")
        self.setToolTip("左键旋转 · 右键平移 · 滚轮缩放 · 双击复位")
        self.camera = Camera()
        self.scene = None
        self.frame = None
        self.dirty = False
        self.job = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.setInterval(24)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def show_scene(self, scene: Scene):
        self.scene = scene
        self.frame = None
        self.reset()

    def reset(self):
        self.camera = Camera(relief=self.camera.relief)
        self.change()

    def change(self, **kwargs):
        from dataclasses import replace

        self.camera = replace(self.camera, **kwargs)
        self.dirty = True
        self.timer.start()
        self.update()

    def refresh(self):
        if self.job is not None:
            if not self.job.done():
                return
            if self.scene is self.pending and not self.job.cancelled() and not self.job.exception():
                self.frame = self.job.result()
                self.update()
            self.job = None
        if not self.dirty or not self.scene:
            self.timer.stop()
            return
        self.pending = self.scene
        scale = min(2.0, self.devicePixelRatioF(), 2048 / max(self.width(), self.height()))
        self.job = self.worker.submit(
            asyncio.to_thread,
            self.scene.render,
            max(1, int(self.width() * scale)),
            max(1, int(self.height() * scale)),
            self.camera,
        )
        self.dirty = False

    def resizeEvent(self, event):
        self.change()

    def mouseDoubleClickEvent(self, event):
        self.reset()

    def mousePressEvent(self, event):
        self.last = event.position()

    def mouseMoveEvent(self, event):
        if not hasattr(self, "last"):
            return
        dist = event.position() - self.last
        self.last = event.position()
        cam = self.camera
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.change(
                yaw=cam.yaw + dist.x() * 0.01,
                pitch=max(-1.53, min(1.57, cam.pitch + dist.y() * 0.01)),
            )
        else:
            self.change(
                pan=(cam.pan[0] + dist.x() / self.width(), cam.pan[1] + dist.y() / self.height())
            )

    def wheelEvent(self, event):
        self.change(
            zoom=max(0.25, min(15, self.camera.zoom * 1.12 ** (event.angleDelta().y() / 120)))
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.frame:
            painter.drawImage(QRectF(self.rect()), self.frame)
        else:
            painter.fillRect(self.rect(), QColor("#263541"))
            painter.setPen(QColor("#d7e3ec"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "正在计算可见表面…" if self.scene else "在此查看三维蓝图",
            )
        painter.end()
