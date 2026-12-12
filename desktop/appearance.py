"""Launch controls and scalable line icons."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "cube": "M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",
    "back": "M19 12H5m7-7-7 7 7 7",
    "settings": "M4 7h6m4 0h6M4 17h11m4 0h1M10 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0"
    "M15 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
    "persona": "M5 4h14q2 0 2 2v10q0 2-2 2h-8l-5 3v-3H5q-2 0-2-2V6q0-2 2-2 M9 9v3m6-3v3",
    "advanced": "M11 3h2l1 2 3 1 2-1 2 3-1 2v4l1 2-2 3-2-1-3 1-1 2h-2l-1-2-3-1-2 1-2-3"
    " 1-2v-4L3 8l2-3 2 1 3-1z M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    "home": "M3 10l9-8 9 8v10H15v-7H9v7H3z",
    "logs": "M3 11a9 9 0 1 1 2 7 M3 4v7h6 M12 7v5l4 2",
    "model": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
    "player": "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-1q0-6 8-6t8 6v1",
    "game": "M7 6h10q3 0 4 5l1 6q0 4-3 2l-4-4H9l-4 4q-3 2-3-2l1-6q1-5 4-5z "
    "M6 10.5h4M8 8.5v4M15 11.5h.2M18 9.5h.2",
    "mod": "M4 5h5a3 3 0 1 1 6 0h5v5a3 3 0 1 0 0 6v5h-5a3 3 0 1 0-6 0H4v-5a3 3 0 1 0 0-6z",
    "play": "M6 4L19 12 6 20Z",
    "stop": "M5 5h14v14H5z",
    "download": "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
}


def icon(name: str, size: int = 18, color: str = "#c1c5c4") -> QIcon:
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
    background: #1a1c1d; border: none;
}
QWidget#sidebar { background: #151718; border-right: 1px solid #2d2d2d; }
QLabel, QCheckBox, QPushButton, QStatusBar {
    font-size: 13px; color: #e7ebe9; background: transparent;
}
QLabel#brand { font-size: 16px; font-weight: 600; color: #f2f2f2; }
QLabel#mode, QLabel#caption { font-size: 12px; color: #959e9b; }
QLabel#secondary { color: #acb3b1; }
QLabel#title { font-size: 21px; font-weight: 600; color: #f3f3f3; }
QLabel#status { font-size: 27px; font-weight: 600; color: #f3f3f3; }

QWidget#divider { background: #353535; }
QPushButton {
    padding: 6px 13px; background: #2b2e2f; border: 1px solid #3c4041;
    border-radius: 9px; min-height: 18px;
}
QPushButton:hover { background: #383c3d; }
QPushButton:pressed { background: #262626; }
QPushButton:disabled { color: #858585; background: #272727; border-color: #333; }
QPushButton:focus { border-color: #999; }
QPushButton#nav {
    text-align: left; padding: 8px 10px; color: #c4c4c4;
    background: transparent; border: 1px solid transparent; border-radius: 9px;
}
QPushButton#nav:hover { background: #242424; }

QPushButton#nav:focus:!checked { border-color: #484848; }
QPushButton#primary {
    background: #bde9bb; border: 1px solid #bde9bb; color: #142819; font-weight: 600;
}
QPushButton#primary:hover { background: #d1f4ce; }
QPushButton#primary:pressed { background: #ccc; }
QPushButton#primary:disabled { background: #363a39; border-color: #363a39; color: #bcbcbc; }

QLabel#details { color: #aeb5b4; font-size: 14px; }
QLabel#field { font-size: 13px; color: #afb6b4; }
QLabel#value { color: #eff3f1; font-weight: 500; font-size: 14px; }
QWidget#summary {
    background: #222526; border: 1px solid #323637; border-radius: 16px;
}
QWidget#vline { background: #3a3d3e; }
QPushButton#launch, QPushButton#halt, QPushButton#resolve {
    border: 1px solid #bde9bb; color: #15281f; background: #bde9bb;
    min-height: 44px; border-radius: 22px; padding: 0 24px; font-size: 15px; font-weight: 600;
}
QPushButton#launch:hover, QPushButton#resolve:hover { background: #d9f7d5; }
QPushButton#launch:pressed, QPushButton#resolve:pressed { background: #9acd9d; }
QPushButton#halt { background: #2c3030; border: 1px solid #4a504e; color: #eee; }
QPushButton#halt:hover { background: #414746; }
QPushButton#launch:disabled, QPushButton#halt:disabled {
    background: #303433; color: #959c98; border-color: #383c3c;
}
QPushButton#quiet, QPushButton#link {
    background: transparent; border: 1px solid transparent; color: #c5cbc9; padding: 6px 9px;
}
QPushButton#link { color: #b6dbb6; }
QPushButton#quiet:hover, QPushButton#link:hover { background: #2a2e2f; }
QPushButton#quiet:focus, QPushButton#link:focus, QPushButton#halt:focus { border-color: #67736a; }
QPushButton#nav:checked {background: #2d3431; color: #daf4d8;}
QLabel#info { background: #242829; padding: 14px; border-radius: 10px; color: #c3ccc8; }
QLabel#dirtyBanner { background: #333029; padding: 10px; border-radius: 8px; color: #eed8af; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    font-size: 13px; color: #edf0ee; background: #242728; border: 1px solid #404040;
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
    color: #edf0ee; background: #242728; selection-background-color: #464646;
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
QTreeWidget { background: transparent; border: 0; color: #e7ebe9; font-size: 13px; }
QHeaderView, QHeaderView::section {
    background: #1a1c1d; border: none; color: #aaa; font-size: 12px;
}
QHeaderView::section { padding: 9px 0; border-bottom: 1px solid #383c3d; }
QTreeWidget::item { padding: 11px 0; border-bottom: 1px solid #2b2e2f; }
QPlainTextEdit { background: #1a1a1a; padding: 12px; border-color: #343434; }
QScrollBar:vertical { width: 7px; background: transparent; }
QScrollBar::handle:vertical { background: #505050; min-height: 25px; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""".replace("ASSETS", Path(__file__).parent.as_posix())
