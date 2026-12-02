# -*- coding: utf-8 -*-
"""启动环境扫描浮层（设计文档 5.7.1）。

白色圆片居中 + 3 个品牌蓝小球沿半径 130px 轨道匀速旋转（单圈 2.4s），
每球带 30° 弧形拖尾（不透明度 0.85 → 0），圆片内滚动显示最多 3 行扫描反馈；
S5 安装内置包时在圆片下方显示进度条与百分比。
"""
import math

from PySide6.QtCore import (
    QElapsedTimer, QPointF, QRect, QRectF, Qt, QTimer,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from app.ui import theme

DISC_R = 80
ORBIT_R = 130
BALL_R = 6
TRAIL_ARC = 30.0   # 度
TRAIL_SEG = 22
ROT_MS = 2400.0
MAX_LINES = 3


class SplashScreen(QWidget):

    def __init__(self):
        super().__init__()
        # 用普通窗口而非 Qt.SplashScreen：启动阶段就要在任务栏显示应用图标。
        self.setWindowFlags(
            Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setWindowTitle("SCR PyFluent WorkBench")
        self.setAttribute(Qt.WA_TranslucentBackground)
        size = (ORBIT_R + 40) * 2
        self.setFixedSize(size, size)

        self._lines = []          # 圆片内显示的反馈行
        self._progress = None     # S5 安装进度 0~1；None 表示隐藏
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    # ---- 对外接口 -------------------------------------------------------
    def push_step(self, text: str):
        """新行推入（超出 3 行时旧行移出）。"""
        if not text.startswith("S5 "):
            self._progress = None
        self._lines.append(text[:14])
        if len(self._lines) > MAX_LINES:
            self._lines.pop(0)
        self.update()

    def push_progress(self, value):
        """S5 安装内置包的进度（0~1）；传 None 隐藏进度条。"""
        self._progress = (
            None if value is None else max(0.0, min(1.0, float(value)))
        )
        self.update()

    # ---- 绘制 -----------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx = self.width() / 2
        cy = self.height() / 2

        # 圆片双层柔和投影：0 8px 24px .10 + 0 2px 6px .06，用径向渐变近似
        halo = QRadialGradient(QPointF(cx, cy), float(DISC_R + 26))
        halo.setColorAt(0.0, QColor(27, 36, 48, 26))
        halo.setColorAt(DISC_R / (DISC_R + 26), QColor(27, 36, 48, 15))
        halo.setColorAt(1.0, QColor(27, 36, 48, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), float(DISC_R + 26), float(DISC_R + 26))

        # 白色圆片
        p.setBrush(theme.qcolor(theme.CANVAS))
        p.setPen(QPen(theme.qcolor(theme.DIVIDER), 1))
        p.drawEllipse(QPointF(cx, cy), float(DISC_R), float(DISC_R))

        self._draw_balls(p, cx, cy)
        self._draw_lines(p, cx, cy)
        self._draw_progress(p, cx, cy)

    def _draw_progress(self, p, cx, cy):
        if self._progress is None:
            return
        width, height = 168.0, 4.0
        x = cx - width / 2
        y = cy + 96.0
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor(theme.HOVER))
        p.drawRoundedRect(QRectF(x, y, width, height), 2, 2)
        p.setBrush(theme.qcolor(theme.BRAND_HEX))
        p.drawRoundedRect(
            QRectF(x, y, max(height, width * self._progress), height), 2, 2
        )
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_NOTE)
        p.setFont(font)
        p.setPen(theme.qcolor(theme.TEXT_DIM))
        p.drawText(
            QRect(int(cx - 100), int(y + 8), 200, 18),
            Qt.AlignHCenter | Qt.AlignTop,
            f"正在安装内置包 {int(self._progress * 100)}%",
        )

    def _draw_balls(self, p, cx, cy):
        base = (self._elapsed.elapsed() % ROT_MS) / ROT_MS * 360.0
        for i in range(3):
            ang = math.radians(base + i * 120.0)
            # 30° 弧形拖尾：自球位向运动反方向渐隐（0.85 → 0）
            trail_pen = QPen()
            trail_pen.setWidthF(4.0)
            trail_pen.setCapStyle(Qt.RoundCap)
            prev = None
            for s in range(TRAIL_SEG):
                frac = s / (TRAIL_SEG - 1)          # 0 拖尾端 → 1 球
                a = ang - math.radians(TRAIL_ARC) * (1.0 - frac)
                pt = QPointF(cx + ORBIT_R * math.cos(a), cy + ORBIT_R * math.sin(a))
                if prev is not None:
                    alpha = int(0.85 * (frac ** 1.4) * 255)
                    trail_pen.setColor(theme.qcolor(theme.BRAND_HEX, alpha))
                    p.setPen(trail_pen)
                    p.drawLine(prev, pt)
                prev = pt
            # 小球同色微光晕：模糊半径 3px，不透明度 ≤ 0.25
            bx = cx + ORBIT_R * math.cos(ang)
            by = cy + ORBIT_R * math.sin(ang)
            glow = QRadialGradient(QPointF(bx, by), float(BALL_R + 4))
            glow.setColorAt(0.0, theme.qcolor(theme.BRAND_HEX, 64))
            glow.setColorAt(1.0, theme.qcolor(theme.BRAND_HEX, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(bx, by), float(BALL_R + 4), float(BALL_R + 4))
            # 小球本体
            p.setBrush(theme.qcolor(theme.BRAND_HEX))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(bx, by), float(BALL_R), float(BALL_R))

    def _draw_lines(self, p, cx, cy):
        if not self._lines:
            return
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_NOTE)
        p.setFont(font)
        p.setPen(Qt.NoPen)
        n = len(self._lines)
        block_h = n * 18
        for idx, line in enumerate(self._lines):
            alpha = 102 if idx < n - 1 else 255   # 旧行淡出
            p.setPen(theme.qcolor(theme.TEXT_DIM, alpha))
            p.drawText(
                QRect(
                    int(cx - DISC_R),
                    int(cy - block_h / 2 + idx * 18),
                    DISC_R * 2,
                    18,
                ),
                Qt.AlignHCenter | Qt.AlignVCenter,
                line,
            )
