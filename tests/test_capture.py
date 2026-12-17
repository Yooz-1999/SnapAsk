import pytest
from PySide6.QtCore import QPoint, QRect, QSize

from snapask.capture import CaptureError, Target, pixels, selection


@pytest.mark.parametrize("origin", [QPoint(), QPoint(-1536, 401), QPoint(0, -900)])
@pytest.mark.parametrize("ratio", [1.0, 1.25, 1.5, 2.0])
def test_selection(origin, ratio):
    screen = QRect(origin, QSize(1536, 900))
    image = screen.size() * ratio
    for x, y, left, top in [
        (768, 450, 368, 300),
        (0, 0, 0, 0),
        (1535, 0, 736, 0),
        (0, 899, 0, 600),
        (1535, 899, 736, 600),
    ]:
        rect = selection(screen, origin + QPoint(x, y))
        assert rect == QRect(origin + QPoint(left, top), QSize(800, 300))
        assert pixels(screen, rect, image) == QRect(
            round(left * ratio), round(top * ratio), round(800 * ratio), round(300 * ratio)
        )


def test_last_column_and_row_included():
    screen = QRect(-1365, 0, 1365, 767)
    rect = selection(screen, screen.bottomRight())
    result = pixels(screen, rect, QSize(1710, 959))
    assert result.bottomRight() == QPoint(1709, 958)


def test_small_screen_is_clipped():
    screen = QRect(-640, -200, 640, 200)
    assert selection(screen, screen.center()) == screen
    assert pixels(screen, screen, QSize(1280, 400)) == QRect(0, 0, 1280, 400)


def test_reject_bad_target(qapp):
    with pytest.raises(CaptureError):
        Target.at(QPoint(999999, 999999))
    with pytest.raises(CaptureError):
        selection(QRect(0, 0, 1000, 700), QPoint(-1, -1))
    with pytest.raises(CaptureError):
        pixels(QRect(0, 0, 800, 600), QRect(799, 0, 50, 50), QSize(100, 100))
    with pytest.raises(CaptureError):
        pixels(QRect(0, 0, 800, 600), QRect(0, 0, 50, 50), QSize())
    t = Target.at(qapp.primaryScreen().geometry().center())
    with pytest.raises(CaptureError):
        Target(None, t.bounds, t.rect, t.ratio).check()
    with pytest.raises(CaptureError):
        Target(t.screen, t.bounds, t.rect, t.ratio + 1).check()
