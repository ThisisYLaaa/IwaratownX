"""Antigravity 平滑动态效果与自定义控件库
包含页面过渡动画、分段滑动胶囊切换器、平滑开关、流光进度条与浮动 Toast 通知。
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QWidget,
)

from iwaratownx.ui.theme import DARK_PALETTE, ThemePalette


class AnimatedStackedWidget(QStackedWidget):
    """带平滑淡入与微距上浮动画的页面容器（动画结束后立即卸载 Effect，杜绝闪烁）。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._anim_group: Optional[QParallelAnimationGroup] = None
        self._active_widget: Optional[QWidget] = None

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if index < 0 or index >= self.count():
            return
        if index == self.currentIndex():
            return

        # 清理上一轮尚未结束的动画与透明效果
        if self._anim_group is not None:
            self._anim_group.stop()
            self._anim_group.deleteLater()
            self._anim_group = None
        if self._active_widget is not None:
            self._active_widget.setGraphicsEffect(None)
            self._active_widget = None

        super().setCurrentIndex(index)
        next_widget = self.widget(index)
        if next_widget is None or not self.isVisible():
            return

        effect = QGraphicsOpacityEffect(next_widget)
        effect.setOpacity(0.0)
        next_widget.setGraphicsEffect(effect)
        self._active_widget = next_widget

        fade_anim = QPropertyAnimation(effect, b"opacity", self)
        fade_anim.setDuration(200)
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)
        fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        end_pos = next_widget.pos()
        start_pos = QPoint(end_pos.x(), end_pos.y() + 10)
        slide_anim = QPropertyAnimation(next_widget, b"pos", self)
        slide_anim.setDuration(200)
        slide_anim.setStartValue(start_pos)
        slide_anim.setEndValue(end_pos)
        slide_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(fade_anim)
        group.addAnimation(slide_anim)

        def _cleanup() -> None:
            if next_widget is not None:
                next_widget.setGraphicsEffect(None)
                next_widget.move(end_pos)
            self._active_widget = None
            self._anim_group = None

        group.finished.connect(_cleanup)
        self._anim_group = group
        group.start()


class SegmentedSwitch(QWidget):
    """Antigravity 分段胶囊选择器，带平滑弹性滑块指示器。"""

    current_changed = Signal(int, str)

    def __init__(
        self,
        items: List[Tuple[str, str]],
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._items: List[Tuple[str, str]] = list(items)
        self._palette: ThemePalette = palette
        self._current_index: int = 0
        self._thumb_x: float = 0.0
        self._hover_index: int = -1

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)

    def sizeHint(self) -> QSize:
        width = max(140, len(self._items) * 84)
        return QSize(width, 34)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def set_items(self, items: List[Tuple[str, str]]) -> None:
        self._items = list(items)
        if self._current_index >= len(self._items):
            self._current_index = 0
        self._snap_thumb()
        self.update()

    def current_index(self) -> int:
        return self._current_index

    def current_key(self) -> str:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][0]
        return ""

    def set_current_index(self, index: int, emit_signal: bool = False) -> None:
        if not (0 <= index < len(self._items)):
            return
        if index == self._current_index:
            return
        self._current_index = index
        target_x = self._segment_x(index)
        self._anim.stop()
        self._anim.setStartValue(self._thumb_x)
        self._anim.setEndValue(target_x)
        self._anim.start()
        if emit_signal:
            self.current_changed.emit(index, self._items[index][0])

    def set_current_key(self, key: str, emit_signal: bool = False) -> None:
        for idx, (k, _) in enumerate(self._items):
            if k == key:
                self.set_current_index(idx, emit_signal=emit_signal)
                break

    def _segment_width(self) -> float:
        n = max(1, len(self._items))
        return max(10.0, (self.width() - 6.0) / n)

    def _segment_x(self, index: int) -> float:
        return 3.0 + index * self._segment_width()

    def _snap_thumb(self) -> None:
        self._thumb_x = self._segment_x(self._current_index)

    def _on_anim_value(self, value) -> None:
        self._thumb_x = float(value)
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._anim.state() != QVariantAnimation.State.Running:
            self._snap_thumb()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        seg_w = self._segment_width()
        idx = int((event.position().x() - 3.0) // seg_w)
        if not (0 <= idx < len(self._items)):
            idx = -1
        if idx != self._hover_index:
            self._hover_index = idx
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_index = -1
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._items:
            seg_w = self._segment_width()
            idx = int((event.position().x() - 3.0) // seg_w)
            idx = max(0, min(len(self._items) - 1, idx))
            self.set_current_index(idx, emit_signal=True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setBrush(QColor(self._palette.bg_input))
        p.setPen(QPen(QColor(self._palette.border), 1.0))
        p.drawRoundedRect(rect, 10.0, 10.0)

        if not self._items:
            return

        seg_w = self._segment_width()
        thumb_rect = QRectF(self._thumb_x, 3.0, seg_w, self.height() - 6.0)
        grad = QLinearGradient(thumb_rect.topLeft(), thumb_rect.topRight())
        grad.setColorAt(0.0, QColor(self._palette.accent))
        grad.setColorAt(1.0, QColor(self._palette.accent_secondary))
        p.setBrush(grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(thumb_rect, 8.0, 8.0)

        font = QFont(self.font())
        font.setPointSize(9)
        p.setFont(font)

        for idx, (_, label) in enumerate(self._items):
            item_rect = QRectF(3.0 + idx * seg_w, 3.0, seg_w, self.height() - 6.0)
            if idx == self._current_index:
                font.setWeight(QFont.Weight.DemiBold)
                p.setFont(font)
                p.setPen(QColor("#FFFFFF"))
            elif idx == self._hover_index:
                font.setWeight(QFont.Weight.Medium)
                p.setFont(font)
                p.setPen(QColor(self._palette.text))
            else:
                font.setWeight(QFont.Weight.Medium)
                p.setFont(font)
                p.setPen(QColor(self._palette.text_muted))
            p.drawText(item_rect, Qt.AlignmentFlag.AlignCenter, label)


class ToggleSwitch(QWidget):
    """带文字标签的 Antigravity 平滑胶囊开关。"""

    toggled = Signal(bool)

    def __init__(
        self,
        text: str = "",
        checked: bool = False,
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._text = text
        self._checked = checked
        self._palette = palette
        self._progress: float = 1.0 if checked else 0.0

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(28)

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        text_w = fm.horizontalAdvance(self._text) + 10 if self._text else 0
        return QSize(40 + text_w, 28)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self.updateGeometry()
        self.update()

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, checked: bool, emit_signal: bool = False) -> None:  # noqa: N802
        if checked == self._checked:
            return
        self._checked = checked
        self._anim.stop()
        self._anim.setStartValue(self._progress)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()
        if emit_signal:
            self.toggled.emit(checked)

    def _on_anim(self, val) -> None:
        self._progress = float(val)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked, emit_signal=True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        track_w, track_h = 36.0, 20.0
        track_y = (self.height() - track_h) / 2.0
        track_rect = QRectF(1.0, track_y, track_w, track_h)

        off_color = QColor(self._palette.border_strong)
        on_color = QColor(self._palette.accent)
        t = self._progress
        blended = QColor(
            int(off_color.red() + (on_color.red() - off_color.red()) * t),
            int(off_color.green() + (on_color.green() - off_color.green()) * t),
            int(off_color.blue() + (on_color.blue() - off_color.blue()) * t),
        )
        p.setBrush(blended)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)

        knob_d = 14.0
        knob_x = 4.0 + (track_w - knob_d - 6.0) * t
        knob_y = track_y + (track_h - knob_d) / 2.0
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, knob_y, knob_d, knob_d))

        if self._text:
            text_rect = QRectF(
                track_w + 8.0, 0.0, self.width() - track_w - 8.0, self.height()
            )
            p.setPen(
                QColor(
                    self._palette.text if self._checked else self._palette.text_muted
                )
            )
            p.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._text,
            )


class SmoothProgressBar(QWidget):
    """平滑插值 + Antigravity 渐变流光进度条，支持不确定态循环流光。"""

    def __init__(
        self,
        palette: ThemePalette = DARK_PALETTE,
        height: int = 8,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._value: float = 0.0
        self._display_value: float = 0.0
        self._indeterminate: bool = False
        self._shimmer_pos: float = -0.3

        self._value_anim = QVariantAnimation(self)
        self._value_anim.setDuration(180)
        self._value_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._value_anim.valueChanged.connect(self._on_val_anim)

        self._shimmer_anim = QVariantAnimation(self)
        self._shimmer_anim.setDuration(1350)
        self._shimmer_anim.setStartValue(-0.35)
        self._shimmer_anim.setEndValue(1.35)
        self._shimmer_anim.setLoopCount(-1)
        self._shimmer_anim.valueChanged.connect(self._on_shimmer_anim)

        self.setFixedHeight(height)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def value(self) -> float:
        return self._value

    def setValue(self, val: float) -> None:  # noqa: N802
        clamped = max(0.0, min(100.0, float(val)))
        self._value = clamped
        if self._indeterminate:
            self.setIndeterminate(False)
        self._value_anim.stop()
        self._value_anim.setStartValue(self._display_value)
        self._value_anim.setEndValue(clamped)
        self._value_anim.start()

    def setIndeterminate(self, enabled: bool) -> None:  # noqa: N802
        if enabled == self._indeterminate:
            return
        self._indeterminate = enabled
        if enabled:
            self._shimmer_anim.start()
        else:
            self._shimmer_anim.stop()
        self.update()

    def _on_val_anim(self, val) -> None:
        self._display_value = float(val)
        self.update()

    def _on_shimmer_anim(self, val) -> None:
        self._shimmer_pos = float(val)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        radius = h / 2.0
        track_rect = QRectF(0.0, 0.0, w, h)

        clip = QPainterPath()
        clip.addRoundedRect(track_rect, radius, radius)
        p.setClipPath(clip)

        p.fillRect(track_rect, QColor(self._palette.bg_input))

        if self._indeterminate:
            bar_w = max(36.0, w * 0.32)
            x = (w + bar_w) * ((self._shimmer_pos + 0.35) / 1.7) - bar_w
            seg_rect = QRectF(x, 0.0, bar_w, h)
            grad = QLinearGradient(seg_rect.topLeft(), seg_rect.topRight())
            grad.setColorAt(0.0, QColor(self._palette.accent_secondary))
            grad.setColorAt(0.5, QColor(self._palette.accent))
            grad.setColorAt(1.0, QColor(self._palette.accent_cyan))
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(seg_rect, radius, radius)
            return

        if self._display_value > 0.2:
            fill_w = max(h, w * (self._display_value / 100.0))
            fill_rect = QRectF(0.0, 0.0, fill_w, h)
            grad = QLinearGradient(0.0, 0.0, w, 0.0)
            grad.setColorAt(0.0, QColor(self._palette.accent))
            grad.setColorAt(0.6, QColor(self._palette.accent_secondary))
            grad.setColorAt(1.0, QColor(self._palette.accent_cyan))
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(fill_rect, radius, radius)


class _ToastWidget(QFrame):
    """单个浮动胶囊 Toast 通知卡片。"""

    closed = Signal(object)

    def __init__(
        self,
        message: str,
        level: str,
        palette: ThemePalette,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setWindowFlags(Qt.WindowType.SubWindow)

        accent_map = {
            "success": palette.success,
            "warning": palette.warning,
            "error": palette.danger,
            "info": palette.accent,
        }
        icon_map = {
            "success": "●",
            "warning": "▲",
            "error": "✕",
            "info": "✦",
        }
        dot_color = accent_map.get(level, palette.accent)
        icon_char = icon_map.get(level, "✦")

        self.setStyleSheet(
            f"""
            QFrame {{
                background-color: {palette.bg_card};
                border: 1px solid {palette.border_strong};
                border-radius: 12px;
            }}
            """
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 16, 10)
        layout.setSpacing(10)

        dot = QLabel(icon_char)
        dot.setStyleSheet(f"color: {dot_color}; font-weight: 700; border: none;")
        layout.addWidget(dot)

        lbl = QLabel(message)
        lbl.setStyleSheet(f"color: {palette.text}; font-size: 13px; border: none;")
        lbl.setWordWrap(False)
        layout.addWidget(lbl)

        self.adjustSize()

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        self._fade_anim: Optional[QPropertyAnimation] = None
        self._pos_anim: Optional[QPropertyAnimation] = None

    def show_animated(self, target_pos: QPoint, duration_ms: int = 2800) -> None:
        self.move(target_pos.x(), target_pos.y() + 14)
        self.show()
        self.raise_()

        self._fade_anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade_anim.setDuration(180)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()

        self._pos_anim = QPropertyAnimation(self, b"pos", self)
        self._pos_anim.setDuration(180)
        self._pos_anim.setStartValue(QPoint(target_pos.x(), target_pos.y() + 14))
        self._pos_anim.setEndValue(target_pos)
        self._pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pos_anim.start()

        QTimer.singleShot(duration_ms, self._dismiss)

    def _dismiss(self) -> None:
        anim = QPropertyAnimation(self._effect, b"opacity", self)
        anim.setDuration(220)
        anim.setStartValue(self._effect.opacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(self._on_finished)
        self._fade_anim = anim
        anim.start()

    def _on_finished(self) -> None:
        self.closed.emit(self)
        self.deleteLater()


class ToastManager(QObject):
    """管理窗口右下角浮动 Toast 胶囊队列。"""

    def __init__(self, host: QWidget, palette: ThemePalette = DARK_PALETTE) -> None:
        super().__init__(host)
        self._host = host
        self._palette = palette
        self._active: List[_ToastWidget] = []

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette

    def show(self, message: str, level: str = "info", duration_ms: int = 2800) -> None:
        if not self._host:
            return
        toast = _ToastWidget(message, level, self._palette, self._host)
        toast.closed.connect(self._on_toast_closed)
        self._active.append(toast)
        self._reposition(toast, duration_ms)

    def _reposition(self, new_toast: _ToastWidget, duration_ms: int) -> None:
        margin_right = 24
        margin_bottom = 44
        gap = 8
        y_offset = margin_bottom
        for t in reversed(self._active[:-1]):
            y_offset += t.height() + gap

        x = max(16, self._host.width() - new_toast.width() - margin_right)
        y = max(16, self._host.height() - new_toast.height() - y_offset)
        new_toast.show_animated(QPoint(x, y), duration_ms=duration_ms)

    def _on_toast_closed(self, toast: _ToastWidget) -> None:
        if toast in self._active:
            self._active.remove(toast)


def fade_in_window(widget: QWidget, duration_ms: int = 220) -> None:
    """窗口首次出现时的平滑透明度淡入。"""
    widget.setWindowOpacity(0.0)
    anim = QPropertyAnimation(widget, b"windowOpacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._startup_fade_anim = anim  # type: ignore[attr-defined]
    anim.start()
