"""Runtime language for the desktop. Never rewrite a model request or user profile."""

from pathlib import Path
from typing import TYPE_CHECKING

from .profiles import home_config_dir

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

_current = "zh"
# Only UI constants belong here. Interpolate values *after* selecting the template.
_to_english: dict[str, str] = {}
_to_chinese: dict[str, str] = {}


def is_english() -> bool:
    return _current == "en"


def language(zh: str, en: str) -> str:
    """Select a static pair and register its captions for in-place language changes."""
    if zh != en:
        _to_english.setdefault(zh.strip(), en.strip())
        _to_chinese.setdefault(en.strip(), zh.strip())
    return en if is_english() else zh


def set_language(code: str) -> None:
    global _current
    if code not in ("zh", "en"):
        raise ValueError("Unsupported desktop language")
    _current = code


def _path() -> Path:
    return home_config_dir() / "desktop-language"


def load_language() -> str:
    try:
        with _path().open("rb") as source:
            value = source.read(3)
    except OSError:
        value = b""
    set_language("en" if value == b"en" else "zh")
    return _current


def save_language(code: str) -> None:
    from PySide6.QtCore import QIODevice, QSaveFile

    if code not in ("zh", "en"):
        raise ValueError("Unsupported desktop language")
    target = _path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = QSaveFile(str(target))
    if (
        not file.open(QIODevice.OpenModeFlag.WriteOnly)
        or file.write(code.encode("ascii")) != 2
        or not file.commit()
    ):
        raise OSError(file.errorString())
    set_language(code)


def caption(text: str) -> str:
    """Translate a complete caption, preserving alignment spaces and unknown content."""
    table = _to_english if is_english() else _to_chinese
    key = text.strip()
    if key and key in table:
        return text.replace(key, table[key], 1)
    return text


def retranslate(root: "QWidget") -> None:
    """Update labels without rebuilding the window, writing settings or restarting work."""
    from PySide6.QtCore import QSignalBlocker
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (
        QAbstractButton,
        QAbstractSpinBox,
        QComboBox,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QTreeWidget,
        QWidget,
    )

    for control in root.findChildren(QWidget):
        for prop in ("accessibleName", "accessibleDescription", "toolTip"):
            value = control.property(prop)
            if value and value != caption(value):
                control.setProperty(prop, caption(value))
        if control.property("i18nData"):
            continue
        if isinstance(control, (QLabel, QAbstractButton)):
            text = control.text()
            if text and text != caption(text):
                control.setText(caption(text))
        elif isinstance(control, QComboBox) and not control.isEditable():
            with QSignalBlocker(control):
                for index in range(control.count()):
                    text = control.itemText(index)
                    if text and text != caption(text):
                        control.setItemText(index, caption(text))
        elif isinstance(control, (QLineEdit, QPlainTextEdit)):
            control.setPlaceholderText(caption(control.placeholderText()))
        elif isinstance(control, QAbstractSpinBox):
            with QSignalBlocker(control):
                control.setPrefix(caption(control.prefix()))
                control.setSuffix(caption(control.suffix()))
        elif isinstance(control, QTreeWidget):
            header = control.headerItem()
            for index in range(control.columnCount()):
                header.setText(index, caption(header.text(index)))
    for action in root.findChildren(QAction):
        text = action.text()
        if text and text != caption(text):
            action.setText(caption(text))
