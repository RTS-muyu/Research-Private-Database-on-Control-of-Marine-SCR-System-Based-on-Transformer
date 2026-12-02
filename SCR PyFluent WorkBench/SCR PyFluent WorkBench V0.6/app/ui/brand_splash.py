# -*- coding: utf-8 -*-
"""自检完成后的品牌浮层（V0.3）。

透明背景，只绘制「白矮星科技」组合标志：
刻度环 + 准星 + 吸积环 + 致密星核 + 中文 / 英文标准字。
动效约 3.4 秒，不可跳过，结束后发出 finished 信号。
"""
import math

from PySide6.QtCore import (
    QElapsedTimer, QPointF, QRectF, Qt, QTimer, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient,
    QPainter, QPen,
)
from PySide6.QtWidgets import QWidget

from app.ui import theme

INK = QColor(22, 35, 44)
BRAND = QColor(0, 166, 224)
BRAND_DEEP = QColor(0, 121, 184)

CN_TEXT = "白矮星科技"
EN_TEXT = "WHITE DWARF TECH"

DURATION = 3.40          # 秒
MARK = 152.0             # LOGO 显示尺寸
GAP = 38.0


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _ease_out(value: float) -> float:
    value = _clamp01(value)
    return 1.0 - (1.0 - value) ** 3


def _ease_in(value: float) -> float:
    value = _clamp01(value)
    return value ** 3


def _window(t: float, start: float, dur: float,
            out_start: float, out_dur: float) -> float:
    """入场进度 × 退场进度，返回 0~1。"""
    enter = _ease_out((t - start) / dur) if dur > 0 else 1.0
    leave = 1.0 - _ease_in((t - out_start) / out_dur)
    return _clamp01(enter) * _clamp01(leave)


class BrandSplash(QWidget):
    """透明品牌浮层：只画标志与文字，不画任何底板。"""

    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(640, 220)

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._done = False

        self._font_cn = QFont()
        self._font_cn.setFamilies(["Microsoft YaHei", "DengXian"])
        self._font_cn.setPixelSize(36)
        self._font_cn.setWeight(QFont.Bold)
        self._font_cn.setLetterSpacing(QFont.AbsoluteSpacing, 7.9)

        self._font_en = QFont()
        self._font_en.setFamilies(["Bahnschrift", "DIN Alternate", "Segoe UI"])
        self._font_en.setPixelSize(13)
        self._font_en.setWeight(QFont.DemiBold)
        self._font_en.setLetterSpacing(QFont.AbsoluteSpacing, 5.4)

        self._fm_cn = QFontMetricsF(self._font_cn)
        self._fm_en = QFontMetricsF(self._font_en)

        self._cn_width = sum(
            self._fm_cn.horizontalAdvance(ch) for ch in CN_TEXT
        ) + 7.9 * (len(CN_TEXT) - 1)
        self._en_width = self._fm_en.horizontalAdvance(EN_TEXT)
        self._text_width = max(self._cn_width, self._en_width, 210.0)

        # 行高按字体度量取，避免裁切遮罩压住字形的上下缘
        self._cn_line_h = self._fm_cn.height() + 4.0
        self._en_line_h = self._fm_en.height() + 4.0
        self._block_h = (
            self._cn_line_h + 12.0 + self._en_line_h + 14.0 + 1.0
        )

        total = MARK + GAP + 1 + GAP + self._text_width
        self._x0 = (self.width() - total) / 2.0
        self._mark_x = self._x0
        self._mark_y = (self.height() - MARK) / 2.0
        self._divider_x = self._x0 + MARK + GAP
        self._text_x = self._divider_x + 1 + GAP
        self._cy = self.height() / 2.0

    # ---- 生命周期 ----------------------------------------------------
    def start(self):
        self._elapsed.start()
        self._timer.start()
        self.show()
        self.raise_()

    def _tick(self):
        self.update()
        if self._elapsed.elapsed() / 1000.0 >= DURATION and not self._done:
            self._done = True
            self._timer.stop()
            self.finished.emit()

    # ---- 绘制 --------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        t = self._elapsed.elapsed() / 1000.0

        self._draw_mark(p, t)
        self._draw_divider(p, t)
        self._draw_text(p, t)
        self._draw_sweep(p, t)
        p.end()

    # ---- LOGO --------------------------------------------------------
    def _draw_mark(self, p, t):
        scale = MARK / 160.0
        p.save()
        p.translate(self._mark_x, self._mark_y)
        p.scale(scale, scale)
        self._draw_ticks(p, t)
        self._draw_ring(p, t)
        self._draw_cross(p, t)
        self._draw_segments(p, t)
        self._draw_core(p, t)
        p.restore()

    def _draw_ring(self, p, t):
        prog = _window(t, 0.05, 1.0, 2.66, 0.45)
        if prog <= 0:
            return
        p.save()
        p.translate(80, 80)
        p.rotate(-32.0 * (1.0 - _ease_out((t - 0.05) / 1.0)))
        p.translate(-80, -80)
        p.setPen(QPen(QColor(22, 35, 44, int(107 * prog)), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(16, 16, 128, 128), 90 * 16,
                  int(-360 * 16 * prog))
        p.restore()

    def _draw_ticks(self, p, t):
        for i in range(24):
            major = i % 6 == 0
            enter = _clamp01((t - (0.48 + i * 0.026)) / 0.22)
            leave = 1.0 - _clamp01((t - (2.62 + i * 0.008)) / 0.30)
            alpha = (0.50 if major else 0.20) * enter * max(0.0, leave)
            if alpha <= 0:
                continue
            inner = 55.0 if major else 59.0
            p.save()
            p.translate(80, 80)
            p.rotate(i * 15.0 - 90.0)
            p.setPen(QPen(
                QColor(22, 35, 44, int(255 * alpha)),
                1.2 if major else 1.0,
            ))
            p.drawLine(QPointF(inner, 0), QPointF(64, 0))
            p.restore()

    def _draw_cross(self, p, t):
        prog = _window(t, 0.55, 0.5, 2.62, 0.30)
        if prog <= 0:
            return
        p.save()
        p.translate(80, 80)
        p.scale(0.9 + 0.1 * prog, 0.9 + 0.1 * prog)
        p.translate(-80, -80)
        p.setPen(QPen(QColor(0, 166, 224, int(191 * prog)), 1.4,
                      Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(80, 16), QPointF(80, 5))
        p.drawLine(QPointF(80, 144), QPointF(80, 155))
        p.drawLine(QPointF(16, 80), QPointF(5, 80))
        p.drawLine(QPointF(144, 80), QPointF(155, 80))
        p.restore()

    def _draw_segments(self, p, t):
        # 后侧两段（深墨）
        self._draw_arc(p, t, 120, 108, 0.30, 2.66, -150,
                       QColor(22, 35, 44), 2.0, 0.55)
        self._draw_arc(p, t, 240, 108, 0.38, 2.66, 150,
                       QColor(22, 35, 44), 2.0, 0.55)
        # 前侧一段（品牌蓝）
        self._draw_arc(p, t, 0, 108, 0.84, 2.68, 115,
                       BRAND, 2.2, 1.0)
        # 伴星
        prog = _window(t, 1.08, 0.36, 2.68, 0.30)
        if prog > 0:
            p.save()
            p.translate(80, 80)
            p.rotate(-18)
            p.translate(-80, -80)
            p.translate(107, 95.59)
            p.scale(0.2 + 0.8 * prog, 0.2 + 0.8 * prog)
            p.translate(-107, -95.59)
            p.setPen(QPen(QColor(255, 255, 255, int(255 * prog)), 2.0))
            p.setBrush(QColor(0, 121, 184, int(255 * prog)))
            p.drawEllipse(QPointF(107, 95.59), 4.0, 4.0)
            p.restore()

    def _draw_arc(self, p, t, start_deg, span_deg, in_start, out_start,
                  entry, color, width, alpha_scale):
        enter = _ease_out((t - in_start) / 0.8)
        leave = 1.0 - _ease_in((t - out_start) / 0.42)
        prog = _clamp01(enter) * _clamp01(leave)
        if prog <= 0:
            return
        p.save()
        p.translate(80, 80)
        p.rotate(-18 + entry * (1.0 - _clamp01(enter)))
        p.translate(-80, -80)
        pen = QPen(QColor(color.red(), color.green(), color.blue(),
                          int(255 * alpha_scale * prog)),
                   width, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(80 - 54, 80 - 18, 108, 36),
                  int(-start_deg * 16), int(-span_deg * 16))
        p.restore()

    def _draw_core(self, p, t):
        enter = _ease_out((t - 0.62) / 0.72)
        leave = 1.0 - _ease_in((t - 2.64) / 0.42)
        prog = _clamp01(enter) * _clamp01(leave)
        if prog <= 0:
            return
        # 闪燃
        flash = (t - 0.62) / 0.70
        if 0 <= flash <= 1:
            p.setPen(QPen(QColor(0, 166, 224, int(190 * (1 - flash))), 1.0))
            p.setBrush(Qt.NoBrush)
            radius = 21.0 * (1.0 + 2.4 * flash)
            p.drawEllipse(QPointF(80, 80), radius, radius)
        # 星核
        p.save()
        p.translate(80, 80)
        p.rotate(-165.0 * (1.0 - _clamp01(enter)))
        factor = 0.4 + 0.6 * _clamp01(enter)
        p.scale(factor, factor)
        p.translate(-80, -80)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 166, 224, int(255 * prog)))
        p.drawEllipse(QPointF(80, 80), 21.0, 21.0)
        p.setBrush(QColor(255, 255, 255, int(242 * prog)))
        p.drawEllipse(QPointF(73.6, 72.4), 4.2, 4.2)
        p.setPen(QPen(QColor(0, 166, 224, int(71 * prog)), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(80, 80), 25.5, 25.5)
        p.restore()

    # ---- 分隔线与文字 ------------------------------------------------
    def _draw_divider(self, p, t):
        prog = _window(t, 1.02, 0.45, 2.66, 0.32)
        if prog <= 0:
            return
        half = 44.0 * prog
        pen = QPen(QColor(22, 35, 44, int(41 * prog)), 1.0)
        p.setPen(pen)
        p.drawLine(QPointF(self._divider_x, self._cy - half),
                   QPointF(self._divider_x, self._cy + half))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 166, 224, int(255 * prog)))
        p.drawRect(QRectF(self._divider_x - 1.5, self._cy - half - 2, 4, 4))
        p.drawRect(QRectF(self._divider_x - 1.5, self._cy + half - 2, 4, 4))

    def _draw_text(self, p, t):
        cn_top = self._cy - self._block_h / 2.0
        en_top = cn_top + self._cn_line_h + 12.0
        underline_y = en_top + self._en_line_h + 14.0
        cn_baseline = cn_top + 2.0 + self._fm_cn.ascent()
        en_baseline = en_top + 2.0 + self._fm_en.ascent()

        # 中文：逐字从遮罩里上推
        p.save()
        p.setClipRect(QRectF(self._text_x - 2, cn_top,
                             self._cn_width + 8, self._cn_line_h))
        p.setFont(self._font_cn)
        p.setPen(INK)
        x = self._text_x
        for index, ch in enumerate(CN_TEXT):
            enter = _ease_out((t - (1.20 + index * 0.07)) / 0.34)
            leave = 1.0 - _ease_in((t - (2.70 + index * 0.02)) / 0.26)
            prog = _clamp01(enter) * _clamp01(leave)
            dy = (1.0 - prog) * self._cn_line_h
            p.drawText(QPointF(x, cn_baseline + dy), ch)
            x += self._fm_cn.horizontalAdvance(ch) + 7.9
        p.restore()

        # 英文：遮罩上推
        en_prog = _window(t, 1.62, 0.55, 2.72, 0.30)
        p.save()
        p.setClipRect(QRectF(self._text_x - 2, en_top,
                             self._en_width + 8, self._en_line_h))
        p.setFont(self._font_en)
        p.setPen(BRAND_DEEP)
        dy = (1.0 - en_prog) * self._en_line_h
        p.drawText(QPointF(self._text_x, en_baseline + dy), EN_TEXT)
        p.restore()

        # 下划线
        line_prog = _window(t, 1.98, 0.60, 2.70, 0.30)
        width = self._text_width * line_prog
        if width > 0:
            grad = QLinearGradient(self._text_x, 0, self._text_x + width, 0)
            grad.setColorAt(0.0, QColor(0, 166, 224, 255))
            grad.setColorAt(1.0, QColor(0, 166, 224, 0))
            p.setPen(QPen(grad, 1.0))
            p.drawLine(QPointF(self._text_x, underline_y),
                       QPointF(self._text_x + width, underline_y))

    def _draw_sweep(self, p, t):
        start, dur = 2.80, 0.55
        if not (start <= t <= start + dur):
            return
        prog = (t - start) / dur
        x = self._x0 - 60 + prog * (MARK + GAP * 2 + self._text_width + 120)
        alpha = int(179 * math.sin(math.pi * prog))
        grad = QLinearGradient(0, self._cy - 110, 0, self._cy + 110)
        grad.setColorAt(0.0, QColor(0, 166, 224, 0))
        grad.setColorAt(0.5, QColor(0, 166, 224, alpha))
        grad.setColorAt(1.0, QColor(0, 166, 224, 0))
        p.setPen(QPen(grad, 2.0))
        p.drawLine(QPointF(x, self._cy - 110), QPointF(x, self._cy + 110))


__all__ = ["BrandSplash"]
