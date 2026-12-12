"""Monochrome desktop controls and scalable line icons."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "cube": "M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",
    "home": "M3 10l9-8 9 8v10H15v-7H9v7H3z",
    "logs": "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M6 9l3 3-3 3 M12 15h5",
    "model": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
    "player": "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-1q0-6 8-6t8 6v1",
    "game": "M7 6h10q3 0 4 5l1 6q0 4-3 2l-4-4H9l-4 4q-3 2-3-2l1-6q1-5 4-5z "
    "M6 10.5h4M8 8.5v4M15 11.5h.2M18 9.5h.2",
    "mod": "M4 5h5a3 3 0 1 1 6 0h5v5a3 3 0 1 0 0 6v5h-5a3 3 0 1 0-6 0H4v-5a3 3 0 1 0 0-6z",
    "play": "M6 4L19 12 6 20Z",
    "stop": "M5 5h14v14H5z",
    "download": "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
}

# A small pixel companion with a blocky headset and two square eyes.
COMPANION = """
<path fill="#dddcd8"
 d="M10 2h4v2h-1v2h5v2h2v2h2v6h-2v2h-3v2h-3v-2h-4v2H7v-2H4v-2H2v-6h2V8h2V6h5V4h-1z"/>
<path fill="#222" d="M6 10h12v6H6z"/>
<path fill="#eee" d="M8 11h2v3H8zM14 11h2v3h-2z"/>
<path fill="#989895" d="M2 10h2v6H2zM20 10h2v6h-2z"/>
"""


def icon(name: str, size: int = 18, color: str = "#c2c2c2") -> QIcon:
    if name == "companion":
        shape = COMPANION
    else:
        fill = color if name in {"play", "stop"} else "none"
        shape = (
            f'<path d="{PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="1.65" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{shape}</svg>'
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


STYLE = """
QMainWindow, QWidget#content, QScrollArea, QWidget#form {
    background: #202020; border: none;
}
QWidget#sidebar { background: #191919; border-right: 1px solid #2d2d2d; }
QLabel, QCheckBox, QPushButton, QStatusBar {
    font-size: 13px; color: #dedede; background: transparent;
}
QLabel#brand { font-size: 15px; font-weight: 600; color: #f2f2f2; }
QLabel#mode, QLabel#caption { font-size: 12px; color: #939393; }
QLabel#secondary { color: #ababab; }
QLabel#title { font-size: 21px; font-weight: 600; color: #f3f3f3; }
QLabel#status { font-size: 24px; font-weight: 600; color: #f3f3f3; }
QLabel#dirtyBanner { padding: 10px; background: #2e2e2e; color: #ddd; }
QWidget#divider { background: #353535; }
QPushButton {
    padding: 6px 13px; background: #303030; border: 1px solid #424242;
    border-radius: 7px; min-height: 18px;
}
QPushButton:hover { background: #393939; }
QPushButton:pressed { background: #262626; }
QPushButton:disabled { color: #858585; background: #272727; border-color: #333; }
QPushButton:focus { border-color: #999; }
QPushButton#nav {
    text-align: left; padding: 8px 10px; color: #c4c4c4;
    background: transparent; border: 1px solid transparent; border-radius: 7px;
}
QPushButton#nav:hover { background: #242424; }
QPushButton#nav:checked { background: #303030; color: #fff; }
QPushButton#nav:focus:!checked { border-color: #484848; }
QPushButton#primary {
    background: #ebebeb; border: 1px solid #ebebeb; color: #181818; font-weight: 600;
}
QPushButton#primary:hover { background: #fff; }
QPushButton#primary:pressed { background: #ccc; }
QPushButton#primary:disabled { background: #444; border-color: #444; color: #bcbcbc; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    font-size: 13px; color: #eee; background: #282828; border: 1px solid #404040;
    padding: 6px 9px; border-radius: 6px; min-height: 19px;
    selection-background-color: #535353; selection-color: white;
}
QComboBox::drop-down { border: none; width: 25px; }
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { border: none; width: 24px; }
QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    width: 11px; height: 11px; image: url("ASSETS/down.svg");
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    width: 11px; height: 11px; image: url("ASSETS/up.svg");
}
QComboBox QAbstractItemView {
    color: #eee; background: #282828; selection-background-color: #464646;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: #858585; }
QCheckBox { spacing: 8px; min-height: 26px; }
QCheckBox::indicator {
    width: 14px; height: 14px; background: #242424; border: 1px solid #666; border-radius: 4px;
}
QCheckBox::indicator:hover { border-color: #aaa; }
QCheckBox::indicator:checked {
    background: #ddd; border-color: #ddd; image: url("ASSETS/check.svg");
}
QTreeWidget { background: transparent; border: 0; color: #dedede; font-size: 13px; }
QHeaderView, QHeaderView::section {
    background: #202020; border: none; color: #aaa; font-size: 12px;
}
QHeaderView::section { padding: 9px 0; border-bottom: 1px solid #393939; }
QTreeWidget::item { padding: 11px 0; border-bottom: 1px solid #303030; }
QPlainTextEdit { background: #1a1a1a; padding: 12px; border-color: #343434; }
QScrollBar:vertical { width: 7px; background: transparent; }
QScrollBar::handle:vertical { background: #505050; min-height: 25px; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""".replace("ASSETS", Path(__file__).parent.as_posix())
