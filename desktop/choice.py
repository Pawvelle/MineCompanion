"""A shared selector with room for a checkmark and a keyboard-only focus ring."""

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionComboBox,
    QStyleOptionViewItem,
)


class _ChoiceRow(QStyledItemDelegate):
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        super().paint(painter, option, index)
        box = self.parent()
        # Hover/keyboard navigation moves the highlight. Keep the tick on the saved choice.
        if index.row() != box.currentIndex() or index.data() != box.currentText():
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(option.rect.right() - 15, option.rect.center().y())
        pen = QPen(option.palette.color(QPalette.ColorRole.Text), 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QPointF(-5, 0), QPointF(-1.5, 3.5))
        painter.drawLine(QPointF(-1.5, 3.5), QPointF(5, -4))
        painter.restore()


class ChoiceBox(QComboBox):
    _keyboard = False

    def __init__(self) -> None:
        super().__init__()
        self.setItemDelegate(_ChoiceRow(self))
        self.view().setObjectName("choices")
        self.view().setTextElideMode(Qt.TextElideMode.ElideRight)
        self.view().viewport().installEventFilter(self)
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # A popup opened with the keyboard may be completed with the mouse.
        if event.type() == QEvent.Type.MouseButtonPress:
            self._keyboard = False
        return super().eventFilter(watched, event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self._keyboard = event.reason() in (
                Qt.FocusReason.TabFocusReason,
                Qt.FocusReason.BacktabFocusReason,
                Qt.FocusReason.ShortcutFocusReason,
            )
        super().focusInEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self._keyboard = True
        self.update()
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._keyboard = False
        self.update()
        super().mousePressEvent(event)

    def initStyleOption(self, option: QStyleOptionComboBox) -> None:
        super().initStyleOption(option)
        if not self._keyboard and not self.isEditable():
            option.state &= ~QStyle.StateFlag.State_HasFocus

    def showPopup(self) -> None:
        if not self.count():
            return
        view = self.view()
        screen = self.screen().availableGeometry()
        # The delegate includes icons and tick padding. Add frame and scrollbar space.
        view.ensurePolished()
        width = max(144, self.width(), min(560, view.sizeHintForColumn(0) + 24))
        view.setMinimumWidth(min(width, screen.width()))
        super().showPopup()
        if not view.isVisible():
            return
        # On macOS the native popup rect covers the label and leaves its arrow behind.
        popup = view.window()
        origin = self.mapToGlobal(QPoint())
        x = min(origin.x(), screen.right() + 1 - popup.width())
        y = origin.y() + self.height() + 4
        above = origin.y() - popup.height() - 4
        if y + popup.height() > screen.bottom() + 1 and above >= screen.top():
            y = above
        y = min(y, screen.bottom() + 1 - popup.height())
        popup.move(max(screen.left(), x), max(screen.top(), y))
