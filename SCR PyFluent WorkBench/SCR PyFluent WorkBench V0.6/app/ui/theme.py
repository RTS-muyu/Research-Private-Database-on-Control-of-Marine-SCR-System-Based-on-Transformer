# -*- coding: utf-8 -*-
"""视觉规范常量（设计文档 5.1~5.4）。

颜色、圆角、字号的唯一权威来源，界面代码不得写死色值。
"""
from PySide6.QtGui import QColor

# 5.1 主题
THEME = "white"
BRAND_HEX = "#00A6E0"       # 品牌蓝
BRAND_DEEP_HEX = "#0079B8"  # 交互深阶

# 5.2 配色
CANVAS = "#FFFFFF"        # 画布 / 卡片
HOVER = "#F4F7FA"         # 分区 / 悬停
DIVIDER = "#E6EDF3"       # 分割线
TEXT_MAIN = "#1B2430"     # 主文字
TEXT_DIM = "#5B6B7C"      # 次文字
SELECTED_BG = "#E8F6FD"   # 淡蓝底（选中态）
ORBIT = "#D6E4EF"         # 5.7.1 启动轨道虚线

# 4.5.3 严重性色（仅用于 3px 竖条 / 6px 圆点）
SEV_RETRY = "#00A6E0"
SEV_WARN = "#E8A33D"
SEV_FATAL = "#D9534F"

# 5.3 圆角
RADIUS_CONTROL = 8
RADIUS_CARD = 12
RADIUS_PILL = 999

# 5.4 排版（px）
FONT_TITLE = 16
FONT_BODY = 14
FONT_NOTE = 12
FONT_MONO = 13
MONO_FAMILIES = ["Consolas", "JetBrains Mono", "Courier New"]
UI_FAMILY = "Microsoft YaHei"


def qcolor(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str.strip())
    c.setAlpha(alpha)
    return c


def make_chevron_png(
    out_path, color: str, size: int = 12, stroke: float = 1.6, direction: str = "down"
):
    """绘制细线 V 形箭头，圆头圆角。

    Qt 的 QSS 无法内联矢量图，故运行时生成 PNG 供 `image: url(...)` 引用。
    direction="down" 用于下拉框，direction="up" 用于数值框的上下步进按钮。
    """
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen

    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    pen = QPen(qcolor(color))
    pen.setWidthF(stroke)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)

    inset = stroke / 2 + 0.5
    mid_x = size / 2.0
    near, far = size * 0.34, size * 0.66
    if direction == "up":
        near, far = far, near

    chevron = QPainterPath()
    chevron.moveTo(inset, near)
    chevron.lineTo(mid_x, far)
    chevron.lineTo(size - inset, near)
    p.drawPath(chevron)
    p.end()
    img.save(str(out_path))
    return out_path


def make_radio_png(out_path, checked: bool, size: int = 16):
    """绘制单选指示圆：未选为灰圈白心，选中为品牌蓝圈 + 蓝心。

    QSS 的粗 border 画不出正圆，故用位图保证圆形精度。
    """
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QImage, QPainter, QPen

    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    ring = BRAND_DEEP_HEX if checked else DIVIDER
    pen = QPen(qcolor(ring))
    pen.setWidthF(1.2)
    p.setPen(pen)
    p.setBrush(qcolor(CANVAS))
    c = size / 2.0
    p.drawEllipse(QPointF(c, c), c - 1.0, c - 1.0)
    if checked:
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(BRAND_DEEP_HEX))
        r = size * 0.26
        p.drawEllipse(QPointF(c, c), r, r)
    p.end()
    img.save(str(out_path))
    return out_path


def make_check_png(out_path, color: str = "#FFFFFF", size: int = 12, stroke: float = 2.0):
    """绘制复选框勾选标记（对勾），供 QCheckBox::indicator:checked 使用。"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen

    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    pen = QPen(qcolor(color))
    pen.setWidthF(stroke)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)

    check = QPainterPath()
    check.moveTo(size * 0.18, size * 0.52)
    check.lineTo(size * 0.42, size * 0.76)
    check.lineTo(size * 0.84, size * 0.26)
    p.drawPath(check)
    p.end()
    img.save(str(out_path))
    return out_path
