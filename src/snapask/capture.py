"""Keep the overlay in Qt coordinates, convert to pixels only when cropping."""

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QGuiApplication, QPixmap, QScreen

AREA = QSize(800, 300)


class CaptureError(Exception):
    pass


def selection(bounds: QRect, point: QPoint, size: QSize = AREA) -> QRect:
    if not bounds.contains(point):
        raise CaptureError("鼠标不在可用屏幕内，请移回目标屏幕再试。")
    size = size.boundedTo(bounds.size())
    x = max(bounds.x(), min(point.x() - size.width() // 2, bounds.right() + 1 - size.width()))
    y = max(bounds.y(), min(point.y() - size.height() // 2, bounds.bottom() + 1 - size.height()))
    return QRect(QPoint(x, y), size)


def pixels(bounds: QRect, rect: QRect, image: QSize) -> QRect:
    if image.isEmpty() or rect.isEmpty() or not bounds.contains(rect):
        raise CaptureError("屏幕尺寸无效，无法取得选区。")
    local = rect.translated(-bounds.topLeft())
    sx, sy = image.width() / bounds.width(), image.height() / bounds.height()
    # Round both half-open edges. This includes the final pixel at fractional DPI.
    left, top = round(local.x() * sx), round(local.y() * sy)
    right = round((local.x() + local.width()) * sx)
    bottom = round((local.y() + local.height()) * sy)
    if right <= left or bottom <= top:
        raise CaptureError("选区为空，请重试。")
    return QRect(left, top, right - left, bottom - top)


@dataclass(frozen=True)
class Target:
    screen: QScreen
    bounds: QRect
    rect: QRect
    ratio: float

    @classmethod
    def at(cls, point: QPoint, size: QSize = AREA):
        screen = QGuiApplication.screenAt(point)
        if screen is None:
            raise CaptureError("找不到鼠标所在的屏幕，请移动鼠标后重试。")
        bounds = screen.geometry()
        return cls(screen, bounds, selection(bounds, point, size), screen.devicePixelRatio())

    def check(self):
        if (
            not any(s is self.screen for s in QGuiApplication.screens())
            or self.screen.geometry() != self.bounds
            or self.screen.devicePixelRatio() != self.ratio
        ):
            raise CaptureError("显示器或缩放设置已改变，请重新截图。")

    def freeze(self) -> QPixmap:
        self.check()
        frame = self.screen.grabWindow(0)
        if frame.isNull():
            raise CaptureError("没有取得屏幕画面，请检查截屏权限后重试。")
        self.check()
        return frame

    def grab(self) -> QPixmap:
        frame = self.freeze()
        return crop_frame(frame, self.bounds, self.rect)


def crop_frame(frame, bounds, rect):
    crop = frame.copy(pixels(bounds, rect, frame.size()))
    if crop.isNull():
        raise CaptureError("无法取得选区图片，请重试。")
    return crop
