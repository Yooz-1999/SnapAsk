"""The only paths between the current in-memory image and the outside world."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog

from snapask.capture import CaptureError


def read_clipboard(clipboard):
    image = clipboard.image()
    if image.isNull():
        raise CaptureError("剪贴板中没有图片。请先复制一张图片再导入。")
    return QPixmap.fromImage(image)


def copy_image(clipboard, pixmap):
    # Do not let a destination app scale the stored image down on Retina.
    image = pixmap.toImage()
    image.setDevicePixelRatio(1.0)
    clipboard.setImage(image)


def pick_destination(parent):
    folder = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
    dialog = QFileDialog(parent, "保存截图", folder, "PNG 图片 (*.png)")
    dialog.setAcceptMode(QFileDialog.AcceptSave)
    dialog.setDefaultSuffix("png")
    dialog.selectFile(datetime.now().strftime("SnapAsk-%Y%m%d-%H%M%S.png"))
    try:
        if dialog.exec() == QFileDialog.Accepted:
            return Path(dialog.selectedFiles()[0])
    finally:
        dialog.deleteLater()
    return None


def save_png(image, path):
    if path.suffix.lower() != ".png":
        raise CaptureError("请选择 .png 文件名，截图仍在内存中。")
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly) or not image.save(output, "PNG") or not output.commit():
        raise CaptureError("保存失败，请检查文件夹权限和磁盘空间。截图仍在内存中。")


def encode_image(image):
    """Encode only visible pixels, without clipboard metadata or hidden RGB under alpha."""
    from PySide6.QtCore import QBuffer, QSize, Qt
    from PySide6.QtGui import QImage, QPainter

    if image.isNull():
        raise CaptureError("没有可以识别的图片。")
    size = image.size()
    if max(size.width(), size.height()) > 2048:
        size.scale(QSize(2048, 2048), Qt.KeepAspectRatio)
        size = size.expandedTo(QSize(1, 1))
    pixels = QImage(size, QImage.Format_RGB32)
    pixels.fill(Qt.white)
    with QPainter(pixels) as p:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(pixels.rect(), image, image.rect())
    buffer = QBuffer()
    if not buffer.open(QIODevice.WriteOnly) or not pixels.save(buffer, "PNG"):
        raise CaptureError("图片编码失败，请尝试缩小选区。")
    return "data:image/png;base64," + bytes(buffer.data().toBase64()).decode("ascii")
