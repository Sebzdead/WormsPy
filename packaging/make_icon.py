"""Generate a multi-resolution Windows .ico file from media/Wormspy.png."""

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter

SIZES = (16, 24, 32, 48, 64, 128, 256)


def _square_image(src: QImage) -> QImage:
    side = max(src.width(), src.height())
    canvas = QImage(side, side, QImage.Format.Format_RGBA8888)
    canvas.fill(0)
    painter = QPainter(canvas)
    painter.drawImage((side - src.width()) // 2, (side - src.height()) // 2, src)
    painter.end()
    return canvas


def _png_bytes(image: QImage, size: int) -> bytes:
    scaled = image.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    scaled.save(buf, "PNG")
    return bytes(buf.data())


def build_ico(src_path: Path, dst_path: Path) -> None:
    """Convert *src_path* to a PNG-encoded multi-size ICO at *dst_path*."""
    src = QImage(str(src_path))
    if src.isNull():
        raise FileNotFoundError(f"Could not read image: {src_path}")
    square = _square_image(src)
    frames = [(size, _png_bytes(square, size)) for size in SIZES]

    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    payload = bytearray()
    for size, data in frames:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        payload += data

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_bytes(header + entries + payload)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    build_ico(root / "media" / "Wormspy.png", root / "packaging" / "wormspy.ico")
