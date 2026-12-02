# -*- coding: utf-8 -*-
"""从 logo.png 生成应用图标（设计文档 8.2 / 8.6）。

- 清理 alpha < 阈值 的近白残影（Photoshop 外发光白雾）
- 输出清理后的 PNG
- 生成多尺寸 app.ico（16~256，PNG 压缩条目，Win10/11 可用）

用法：
  python build/make_icon.py --source logo.png --clean-out logo.png
"""
import argparse
import struct
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

SIZES = [16, 24, 32, 48, 64, 128, 256]


def load_clean(path: Path, threshold: int) -> QImage:
    img = QImage(str(path)).convertToFormat(QImage.Format_ARGB32)
    if img.isNull():
        raise SystemExit(f"无法读取 {path}")
    width, height = img.width(), img.height()
    stride = img.bytesPerLine()
    buf = np.frombuffer(img.bits(), dtype=np.uint8).reshape(height, stride).copy()
    pixels = buf[:, : width * 4].reshape(height, width, 4)
    alpha = pixels[:, :, 3]
    alpha[alpha < threshold] = 0
    data = np.ascontiguousarray(buf)
    return QImage(data.data, width, height, stride,
                  QImage.Format_ARGB32).copy()


def dib_bytes(img: QImage) -> bytes:
    """ICO 内嵌的 32 位 BMP（BITMAPINFOHEADER + BGRA + AND 掩码）。

    全部尺寸使用 BMP 条目，兼容性优于 PNG 条目（Qt / 旧版资源管理器）。
    """
    img = img.convertToFormat(QImage.Format_ARGB32)
    width, height = img.width(), img.height()
    stride = img.bytesPerLine()
    raw = np.frombuffer(img.constBits(), dtype=np.uint8).reshape(height, stride)
    xor = raw[:, : width * 4].reshape(height, width * 4)[::-1]
    header = struct.pack(
        "<IiiHHIIiiII",
        40, width, height * 2, 1, 32, 0, width * height * 4, 0, 0, 0, 0,
    )
    mask_stride = ((width + 31) // 32) * 4
    mask = bytes(mask_stride * height)
    return header + xor.tobytes() + mask


def write_ico(images: dict, out_path: Path):
    """写出 ICO：BMP 条目，宽度 0 表示 256。"""
    entries = []
    payload = []
    offset = 6 + 16 * len(images)
    for size in sorted(images):
        data = dib_bytes(images[size])
        entries.append(struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,
            0 if size >= 256 else size,
            0, 0, 1, 32, len(data), offset,
        ))
        payload.append(data)
        offset += len(data)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as fh:
        fh.write(struct.pack("<HHH", 0, 1, len(images)))
        for entry in entries:
            fh.write(entry)
        for data in payload:
            fh.write(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="logo.png")
    parser.add_argument("--clean-out", default="logo.png")
    parser.add_argument("--ico", default="assets/app.ico")
    parser.add_argument("--png", default="assets/app-256.png")
    parser.add_argument("--threshold", type=int, default=16)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    cleaned = load_clean(root / args.source, args.threshold)

    clean_path = root / args.clean_out
    clean_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned.save(str(clean_path), "PNG")

    images = {
        size: cleaned.scaled(size, size, Qt.KeepAspectRatio,
                             Qt.SmoothTransformation)
        for size in SIZES
    }
    ico_path = root / args.ico
    write_ico(images, ico_path)

    png_path = root / args.png
    png_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned.scaled(256, 256, Qt.KeepAspectRatio,
                   Qt.SmoothTransformation).save(str(png_path), "PNG")

    print(f"cleaned: {clean_path}")
    print(f"ico:     {ico_path}")
    print(f"png:     {png_path}")


if __name__ == "__main__":
    main()
