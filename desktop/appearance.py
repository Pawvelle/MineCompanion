"""Launch controls and scalable line icons."""

import json
from string import Template

from PySide6.QtCore import QIODevice, QSaveFile, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from companion.paths import resource_root

from .profiles import home_config_dir

PATHS = {
    "import": "M3 9V6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5"
    "a2 2 0 0 1-2-2V9h18M12 11v6m-3-3 3 3 3-3",
    "language": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c-6 6-6 14 0 20"
    "M12 2c6 6 6 14 0 20",
    "appearance": "M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20Z M12 2v20M16 5v14M19 8v8",
    "arrow": "M5 12h14m-6-6 6 6-6 6",
    "close": "M6 6l12 12M6 18 18 6",
    "details": "M6 4H18Q21 4 21 7V17Q21 20 18 20H6Q3 20 3 17V7Q3 4 6 4Z M14 4V20",
    "send": "M12 20V4M5 11L12 4L19 11",
    "tail": "M12 3v13m-5-5 5 5 5-5M5 21h14",
    "cube": "M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",
    "back": "M19 12H5m7-7-7 7 7 7",
    "settings": "M4 7h6m4 0h6M4 17h11m4 0h1M10 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0"
    "M15 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
    "persona": "M5 3h14q2 0 2 2v11q0 2-2 2h-8l-5 4v-4H5q-2 0-2-2V5q0-2 2-2 M9 9v3m6-3v3",
    "advanced": "M11 3h2l1 2 3 1 2-1 2 3-1 2v4l1 2-2 3-2-1-3 1-1 2h-2l-1-2-3-1-2 1-2-3"
    " 1-2v-4L3 8l2-3 2 1 3-1z M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    "archive": "M3 4h18v4H3z M5 8v12h14V8 M10 12h4",
    "task": "M9 5h10M9 12h10M9 19h10 M3 5l1 1 2-2M3 12l1 1 2-2M3 19l1 1 2-2",
    "plus": "M12 5v14M5 12h14",
    "minus": "M5 12h14",
    "night": "M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z",
    "light": "M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1 1M18 18l1 1M5 19l1-1M18 6l1-1"
    "M7 12a5 5 0 1 0 10 0a5 5 0 1 0-10 0",
    "terrain": "M2 19l7-13 5 8 3-5 5 10H2zM6.5 11l3 2 2-3",
    "fit": "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 9h6v6H9z",
    "photo": "M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M16 8a1 1 0 1 0 .1 0",
    "pin": "M12 22s8-9 8-13a8 8 0 1 0-16 0c0 4 8 13 8 13z M9 9a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
    "home": "M3 10l9-8 9 8v10H15v-7H9v7H3z",
    "logs": "M3 11a9 9 0 1 1 2 7 M3 4v7h6 M12 7v5l4 2",
    "model": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
    "player": "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-1q0-6 8-6t8 6v1",
    "game": "M7 6h10q3 0 4 5l1 6q0 4-3 2l-4-4H9l-4 4q-3 2-3-2l1-6q1-5 4-5z "
    "M6 10.5h4M8 8.5v4M15 11.5h.2M18 9.5h.2",
    "mod": "M4 5h5a3 3 0 1 1 6 0h5v5a3 3 0 1 0 0 6v5h-5a3 3 0 1 0-6 0H4v-5a3 3 0 1 0 0-6z",
    "play": "M6 5Q6 3 8 4L19 11Q21 12 19 13L8 20Q6 21 6 19Z",
    "stop": "M7 5H17Q19 5 19 7V17Q19 19 17 19H7Q5 19 5 17V7Q5 5 7 5Z",
    "download": "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
}


def line_svg(name: str, color: str) -> bytes:
    shape = (
        f'<path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.65" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{shape}</svg>'
    return svg.encode()


def icon(name: str, size: int = 18, color: str = "#c1c5c4") -> QIcon:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(line_svg(name, color)).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


# Display-only preferences live independently of the launch profile. A theme change
# must work before the user has configured a model. Fabric reads just the skin flag.
def _read() -> dict:
    try:
        data = json.loads((home_config_dir() / "appearance.json").read_text("utf-8"))
    except (ValueError, OSError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def preferences() -> tuple[str, bool]:
    data = _read()
    theme = data.get("theme")
    return theme if theme in ("light", "system") else "dark", data.get("game_skin") is True


def save_preferences(theme: str, game_skin: bool) -> None:
    root = home_config_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = QSaveFile(str(root / "appearance.json"))
    data = {"theme": theme, "game_skin": game_skin}
    content = json.dumps(data).encode()
    if not target.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(target.errorString())
    if target.write(content) != len(content) or not target.commit():
        raise OSError(target.errorString())


DARK = dict(
    bg="#1c1c1d",
    rail="#161617",
    text="#f2f2f2",
    secondary="#b6b6ba",
    muted="#9b9b9f",
    line="#343435",
    border="#454546",
    accent="#ffadc7",
    ink="#202021",
    primary="#f3f3f2",
    control="#252526",
    hover="#323233",
    selected="#303031",
    focus="#c48da1",
    strong="#dcdcdc",
    disabled="#2a2a2b",
    checked="#ffbbd0",
    dim="#8c8c90",
)
LIGHT = dict(
    bg="#fdfdfd",
    rail="#f6f6f6",
    text="#202021",
    secondary="#565659",
    muted="#6a6a6e",
    line="#e8e8e8",
    border="#d9d9db",
    accent="#b04770",
    ink="#ffffff",
    primary="#212122",
    control="#fafafa",
    hover="#ededee",
    selected="#e9e9ea",
    focus="#b35f80",
    strong="#393939",
    disabled="#efeff0",
    checked="#f8c2d3",
    dim="#74747a",
)


def stylesheet(light: bool) -> str:
    values = LIGHT if light else DARK
    return _STYLE.substitute(**values, assets=(resource_root() / "desktop").as_posix())


_STYLE = Template("""
QMainWindow, QDialog, QWidget#content, QScrollArea, QWidget#form { background: $bg; border: none; }
QWidget#modes { background: $rail; border-radius: 12px; border: 1px solid $line; }
QPushButton#switch {
    border: none; background: transparent; color: $secondary;
    padding: 7px 15px; border-radius: 8px; min-height: 18px; font-weight: 500;
}
QPushButton#switch:hover { background: $hover; color: $text; }
QPushButton#switch:checked { background: $selected; color: $text; }
QPushButton#switch:focus { color: $accent; }
QWidget#composer {
    background: $control; border: 1px solid $border; border-radius: 22px;
}
QWidget#split { background: $border; }
QComboBox#intent {
    padding: 5px 8px; background: transparent; border: 1px solid transparent;
    color: $secondary; border-radius: 9px;
}
QComboBox#intent:hover { background: $hover; color: $text; }
QComboBox#intent:on { background: $selected; color: $text; }
QComboBox#intent:focus { border: 1px solid $focus; }
QPushButton#design {
    min-height: 34px; padding: 0 16px; border-radius: 17px;
    background: $primary; border-color: $primary; color: $ink; font-weight: 600;
}
QPushButton#design:hover { background: $strong; }
QPushButton#design:disabled { background: $disabled; border-color: $border; color: $dim; }
QPushButton#quiet:checked {
    background: $selected; color: $text;
}
QComboBox#request, QComboBox#request QLineEdit {
    font-size: 16px; color: $text; background: transparent; border: none; padding: 5px;
}
QComboBox#request:focus { background: $hover; }
QComboBox#compact, QSpinBox#compact { padding: 5px 8px; }
QLabel#accent { color: $accent; font-weight: 500; }
QLabel#sectionTitle { font-size: 17px; font-weight: 600; }
QTreeWidget::item:selected { background: $selected; color: $text; }
QMenu { background: $control; color: $text; padding: 5px; }
QMenu::item { padding: 6px 15px; border-radius: 6px; }
QMenu::item:selected { background: $selected; }
QPushButton#more { padding: 6px 22px 6px 10px; }
QPushButton#more::menu-indicator {
    subcontrol-origin: padding; subcontrol-position: right center; right: 7px;
    width: 13px; height: 13px; image: url("$assets/down.svg");
}
QWidget#stage { background: $selected; border-radius: 14px; }
QWidget#sidebar { background: $rail; }
QLabel, QCheckBox, QPushButton, QStatusBar {
    font-size: 13px; color: $text; background: transparent;
}
QLabel#brand { font-size: 16px; font-weight: 600; }
QLabel#group { font-size: 14px; font-weight: 600; }
QLabel#caption, QLabel#mode { font-size: 12px; color: $muted; }
QLabel#secondary, QLabel#info, QLabel#dirtyBanner { color: $secondary; }
QLabel#info { font-size: 13px; padding: 0 0 8px; }
QLabel#title { font-size: 22px; font-weight: 600; }
QLabel#status { font-size: 26px; font-weight: 600; }
QLabel#details { font-size: 14px; color: $secondary; }
QLabel#field { font-size: 13px; color: $secondary; }
QLabel#value { font-size: 13px; font-weight: 500; }
QLabel#dot { font-size: 10px; color: $accent; }
QWidget#divider { background: $line; }
QProgressBar { border: 0; background: $line; border-radius: 3px; }
QProgressBar::chunk { background: $accent; border-radius: 3px; }
QPushButton {
    padding: 6px 13px; background: $control; border: 1px solid $border;
    border-radius: 9px; min-height: 19px;
}
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $selected; }
QPushButton:disabled { color: $dim; background: $disabled; border-color: $line; }
QPushButton:focus { border-color: $focus; }
QPushButton#nav, QPushButton#quiet {
    color: $secondary; background: transparent; border: 1px solid transparent;
    padding: 7px 10px; border-radius: 8px;
}
QPushButton#nav { text-align: left; }
QPushButton#nav:hover, QPushButton#quiet:hover { background: $hover; color: $text; }
QPushButton#nav:checked { background: $selected; color: $text; font-weight: 500; }
QPushButton#nav:focus:!checked, QPushButton#quiet:focus { border-color: $border; }
QPushButton#launch, QPushButton#resolve, QPushButton#halt {
    min-height: 42px; border-radius: 22px; padding: 0 20px; font-size: 15px;
    font-weight: 500;
}
QPushButton#primary, QPushButton#launch, QPushButton#resolve {
    color: $ink; background: $primary; border-color: $primary; font-weight: 600;
}
QPushButton#primary:hover, QPushButton#launch:hover, QPushButton#resolve:hover {
    background: $strong; border-color: $strong;
}
QPushButton#primary:disabled, QPushButton#launch:disabled, QPushButton#halt:disabled {
    background: $disabled; border-color: $line; color: $dim;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    font-size: 13px; color: $text; background: $control; border: 1px solid $border;
    padding: 7px 10px; border-radius: 8px; min-height: 18px;
    selection-background-color: $strong; selection-color: $ink;
}
QComboBox { combobox-popup: 0; }
QComboBox::drop-down { border: none; width: 30px; }
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { border: none; width: 24px; }
QComboBox::down-arrow {
    width: 15px; height: 15px; image: url("$assets/down.svg");
}
QComboBox::down-arrow:on { image: url("$assets/up.svg"); }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    width: 11px; height: 11px; image: url("$assets/down.svg");
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    width: 11px; height: 11px; image: url("$assets/up.svg");
}
QComboBox QAbstractItemView {
    color: $text; background: $control; selection-background-color: $hover; selection-color: $text;
}
QComboBox QAbstractItemView#choices {
    border: 1px solid $border; border-radius: 9px; padding: 4px; outline: none;
    font-size: 13px;
}
QComboBox QAbstractItemView#choices::item {
    min-height: 30px; padding: 0 30px 0 9px; border-radius: 5px;
}
QComboBox QAbstractItemView#choices::item:selected { background: $hover; color: $text; }
QPushButton#quiet:disabled {color: $dim;}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: $focus; }
QCheckBox { spacing: 8px; min-height: 24px; }
QCheckBox::indicator {
    width: 15px; height: 15px; background: $control; border: 1px solid $focus; border-radius: 5px;
}
QCheckBox::indicator:hover { border-color: $text; }
QCheckBox::indicator:checked {
    background: $checked; border-color: $checked; image: url("$assets/check.svg");
}
QTreeWidget { background: transparent; border: 0; color: $text; font-size: 13px; }
QHeaderView, QHeaderView::section {
    background: $bg; border: none; color: $secondary; font-size: 12px;
}
QHeaderView::section { padding: 9px 0; border-bottom: 1px solid $line; }
QTreeWidget::item { padding: 11px 0; border-bottom: 1px solid $line; }
QPlainTextEdit { background: $bg; padding: 2px; border: 0; }
QPlainTextEdit#feedback {
    padding: 10px; background: $control; border: 1px solid $border; border-radius: 9px;
}
QPlainTextEdit#feedback:focus { border-color: $focus; }
QScrollBar { background: transparent; }
QScrollBar:vertical { width: 7px; }
QScrollBar:horizontal { height: 7px; }
QScrollBar::handle { background: $border; min-height: 25px; min-width: 25px; border-radius: 3px; }
QScrollBar::handle:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
""")
