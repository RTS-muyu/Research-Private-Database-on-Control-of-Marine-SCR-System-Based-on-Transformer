# -*- coding: utf-8 -*-
"""残差 / 监测曲线（设计文档 7.2.2 / 7.2.4）。

自绘折线图：残差用对数纵轴，质量流量用线性纵轴，自动缩放。
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.ui import theme

_PALETTE = (
    theme.BRAND_HEX, theme.SEV_WARN, "#5B8FF9", "#61DDAA",
    "#65789B", "#F6BD16", "#7262FD", "#78D3F8",
)
_MAX_POINTS = 2000


class MonitorChart(QWidget):
    def __init__(self, log_scale: bool = True, x_label: str = "迭代",
                 empty_text: str = "暂无数据", parent=None):
        super().__init__(parent)
        self._log = log_scale
        self._x_label = x_label
        self._empty_text = empty_text
        self._x: list = []
        self._series: dict = {}
        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_x_label(self, text: str):
        self._x_label = text
        self.update()

    def set_empty_text(self, text: str):
        self._empty_text = text
        self.update()

    def clear(self):
        self._x = []
        self._series = {}
        self.update()

    def set_data(self, x, series: dict):
        x = list(x)[-_MAX_POINTS:]
        self._x = x
        self._series = {k: list(v)[-_MAX_POINTS:] for k, v in series.items()}
        self.update()

    # ---- 绘制 --------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), theme.qcolor(theme.CANVAS))

        left, right, top, bottom = 62, 18, 30, 36
        plot = QRectF(left, top, max(10, self.width() - left - right),
                      max(10, self.height() - top - bottom))

        if not self._x or not self._series:
            self._draw_empty(p)
            p.end()
            return

        y_series = [v for v in self._series.values() if v]
        if not y_series:
            self._draw_empty(p)
            p.end()
            return

        if self._log:
            values = [v for s in y_series for v in s if v and v > 0]
            if not values:
                self._draw_empty(p)
                p.end()
                return
            lows = [math.log10(v) for v in values]
            y_lo = math.floor(min(lows))
            y_hi = math.ceil(max(lows))
            if y_hi - y_lo < 2:
                y_hi = y_lo + 2
            if y_hi - y_lo > 12:
                y_hi = y_lo + 12
            self._draw_grid(p, plot, y_lo, y_hi)
        else:
            values = [v for s in y_series for v in s]
            y_lo, y_hi = min(values), max(values)
            if y_hi == y_lo:
                pad = abs(y_hi) * 0.1 or 1.0
                y_lo -= pad
                y_hi += pad
            self._draw_grid(p, plot, y_lo, y_hi)

        self._draw_series(p, plot, y_lo, y_hi)
        self._draw_legend(p, plot)
        p.end()

    def _draw_empty(self, p: QPainter):
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_NOTE)
        p.setFont(font)
        p.setPen(theme.qcolor(theme.TEXT_DIM))
        p.drawText(self.rect(), Qt.AlignCenter, self._empty_text)

    def _draw_grid(self, p: QPainter, plot: QRectF, y_lo: float, y_hi: float):
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_NOTE)
        p.setFont(font)

        if self._log:
            # 对数轴按整数指数取刻度，避免 1e-4 / 1e-3 之间出现重复标签
            span = max(1, int(round(y_hi - y_lo)))
            step = 1 if span <= 8 else 2
            exponents = [y_lo + i * step for i in range(span // step + 1)]
            if exponents[-1] < y_hi:
                exponents.append(y_hi)
            for exp in exponents:
                ratio = (exp - y_lo) / max(1e-9, y_hi - y_lo)
                self._draw_y_line(p, plot, ratio, f"1e{int(round(exp))}")
        else:
            ticks = 4
            for i in range(ticks + 1):
                ratio = i / ticks
                value = y_lo + ratio * (y_hi - y_lo)
                self._draw_y_line(p, plot, ratio, f"{value:.3g}")

        x_ticks = 5
        for i in range(x_ticks + 1):
            ratio = i / x_ticks
            x = plot.left() + ratio * plot.width()
            p.setPen(QPen(theme.qcolor(theme.DIVIDER), 1))
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            if self._x:
                index = int(round(ratio * (len(self._x) - 1)))
                label = str(self._x[index])
                p.setPen(theme.qcolor(theme.TEXT_DIM))
                p.drawText(QRectF(x - 30, plot.bottom() + 6, 60, 18),
                           Qt.AlignCenter, label)

        p.setPen(theme.qcolor(theme.TEXT_DIM))
        p.drawText(QRectF(plot.left(), plot.bottom() + 18,
                          plot.width(), 16),
                   Qt.AlignCenter, self._x_label)

    def _draw_y_line(self, p: QPainter, plot: QRectF, ratio: float, text: str):
        y = plot.bottom() - ratio * plot.height()
        p.setPen(QPen(theme.qcolor(theme.DIVIDER), 1))
        p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        p.setPen(theme.qcolor(theme.TEXT_DIM))
        p.drawText(QRectF(0, y - 8, plot.left() - 8, 16),
                   Qt.AlignRight | Qt.AlignVCenter, text)

    def _draw_series(self, p: QPainter, plot: QRectF, y_lo: float, y_hi: float):
        x_min, x_max = self._x[0], self._x[-1]
        if x_max == x_min:
            x_max = x_min + 1

        def y_pos(value):
            if self._log:
                if not value or value <= 0:
                    return None
                ratio = (math.log10(value) - y_lo) / max(1e-9, y_hi - y_lo)
            else:
                ratio = (value - y_lo) / max(1e-9, y_hi - y_lo)
            return plot.bottom() - ratio * plot.height()

        for index, (name, values) in enumerate(self._series.items()):
            color = _PALETTE[index % len(_PALETTE)]
            pen = QPen(theme.qcolor(color), 1.5)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            last = None
            for i, value in enumerate(values):
                if i >= len(self._x):
                    break
                y = y_pos(value)
                if y is None:
                    last = None
                    continue
                x = plot.left() + (self._x[i] - x_min) / (x_max - x_min) * plot.width()
                point = QPointF(x, y)
                if last is not None:
                    p.drawLine(last, point)
                last = point

    def _draw_legend(self, p: QPainter, plot: QRectF):
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_NOTE)
        p.setFont(font)
        x = plot.left()
        y = 14
        for index, name in enumerate(list(self._series.keys())[:6]):
            color = _PALETTE[index % len(_PALETTE)]
            p.setPen(QPen(theme.qcolor(color), 2))
            p.drawLine(QPointF(x, y), QPointF(x + 16, y))
            p.setPen(theme.qcolor(theme.TEXT_DIM))
            text = str(name)
            width = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QPointF(x + 20, y + 4), text)
            x += 20 + width + 18
            if x > plot.right() - 40:
                break
