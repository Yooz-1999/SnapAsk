"""Opt in on an unlocked desktop. No screenshot is written to disk."""

import os

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from snapask import platform
from snapask.capture import Target
from snapask.ui.windows import Outline

pytestmark = pytest.mark.skipif(
    os.getenv("SNAPASK_LIVE") != "1", reason="requires a visible, authorised desktop"
)


def color(x, y, display):
    return QColor((x // 50 * 47) % 220 + 20, (y // 50 * 61) % 220 + 20, 80 + display * 35)


class Grid(QWidget):
    def __init__(self, index, screen):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.index = index
        self.setScreen(screen)
        self.setGeometry(screen.availableGeometry())

    def paintEvent(self, event):
        with QPainter(self) as p:
            for y in range(0, self.height(), 50):
                for x in range(0, self.width(), 50):
                    p.fillRect(x, y, 50, 50, color(x, y, self.index))
                    p.drawText(x + 2, y + 14, f"{x // 50},{y // 50}")


def test_grid(qapp, qtbot):
    assert platform.permitted(), "allow screen capture for the test runner first"
    frame = Outline()
    qtbot.addWidget(frame)
    assert qapp.screens()
    for index, screen in enumerate(qapp.screens()):
        bounds = screen.geometry()
        grid = Grid(index, screen)
        qtbot.addWidget(grid)
        grid.show()
        grid.raise_()
        qtbot.wait(350)
        print("display", index, bounds, screen.devicePixelRatio(), grid.geometry())
        points = [
            bounds.center(),
            bounds.topLeft(),
            bounds.topRight(),
            bounds.bottomLeft(),
            bounds.bottomRight(),
        ]
        for point in points:
            target = Target.at(point)
            assert target.screen is screen
            frame.place(screen, target.rect)
            qtbot.wait(80)
            print("frame", target.rect, frame.geometry())
            assert frame.geometry() == target.rect
            frame.hide()
            qtbot.wait(120)
            image = target.grab().toImage()
            expected_size = target.rect.size() * screen.devicePixelRatio()
            assert abs(image.width() - expected_size.width()) <= 1
            assert abs(image.height() - expected_size.height()) <= 1
            area = target.rect.intersected(grid.geometry())
            samples = 0
            for y in range(34, grid.height(), 50):
                for x in range(25, grid.width(), 50):
                    pos = grid.geometry().topLeft() + QPoint(x, y)
                    if not area.adjusted(5, 5, -5, -5).contains(pos):
                        continue
                    offset = pos - target.rect.topLeft()
                    at = QPoint(
                        round(offset.x() * image.width() / target.rect.width()),
                        round(offset.y() * image.height() / target.rect.height()),
                    )
                    actual = image.pixelColor(at).getRgb()[:3]
                    expected = color(x, y, index).getRgb()[:3]
                    assert max(abs(a - b) for a, b in zip(actual, expected)) < 12, (
                        point,
                        pos,
                        actual,
                        expected,
                    )
                    samples += 1
            print("verified", image.size(), samples)
            assert samples >= 20
        grid.close()


def test_exclusive_shortcuts(qapp):
    first = platform.native_hotkeys()
    second = platform.native_hotkeys()
    try:
        for key in ("Ctrl+Alt+Shift+7", "Ctrl+Alt+Shift+8"):
            assert first.register(key, lambda: None), "close other shortcut owners before testing"
            assert not second.register(key, lambda: None)
        first.close()
        for key in ("Ctrl+Alt+Shift+7", "Ctrl+Alt+Shift+8"):
            assert second.register(key, lambda: None)
    finally:
        first.close()
        second.close()


def test_drag_uses_frozen_pixels_on_each_display(qapp, qtbot):
    from snapask.capture import crop_frame
    from snapask.settings import Preferences
    from snapask.ui.selector import Selector

    assert platform.permitted()
    selector = Selector()
    qtbot.addWidget(selector)
    for index, screen in enumerate(qapp.screens()):
        grid = Grid(index, screen)
        qtbot.addWidget(grid)
        grid.show()
        grid.raise_()
        qtbot.wait(250)
        target = Target.at(screen.geometry().center())
        source = target.freeze()
        grid.hide()
        selector.present(target, source, Preferences())
        qtbot.wait(100)
        assert selector.geometry() == target.bounds
        start = grid.geometry().topLeft() - target.bounds.topLeft() + QPoint(50, 50)
        end = start + QPoint(400, 200)
        qtbot.mousePress(selector, Qt.LeftButton, pos=end)
        qtbot.mouseMove(selector, start)
        qtbot.mouseRelease(selector, Qt.LeftButton, pos=start)
        assert selector.bar.isVisible()
        image = crop_frame(selector.frame, selector.rect(), selector.rect_selected).toImage()
        assert image.width() == pytest.approx(400 * screen.devicePixelRatio(), abs=1)
        assert image.height() == pytest.approx(200 * screen.devicePixelRatio(), abs=1)
        for x in range(25, 400, 50):
            for y in range(35, 200, 50):
                actual = image.pixelColor(
                    round(x * image.width() / 400), round(y * image.height() / 200)
                ).getRgb()[:3]
                expected = color(x + 50, y + 50, index).getRgb()[:3]
                assert max(abs(a - b) for a, b in zip(actual, expected)) < 12
        print("drag", screen.geometry(), selector.rect_selected, image.size(), "32 samples ok")
        selector.release_frame()
        assert selector.frame is None
