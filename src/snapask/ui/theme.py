"""Shared desktop controls. Use the system font, and adapt live to OS appearance."""

from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QObject, QSize, Qt, Slot
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QStyleOption,
)


@dataclass(frozen=True)
class Colors:
    surface: str
    well: str
    raised: str
    line: str
    text: str
    muted: str
    hover: str
    selected: str
    primary: str
    on_primary: str
    focus: str
    warning: str


LIGHT = Colors(
    "#fafafa",
    "#eff0f1",
    "#ffffff",
    "#dcdee0",
    "#202224",
    "#62676c",
    "#e9ebed",
    "#e0e3e5",
    "#222426",
    "#ffffff",
    "#447798",
    "#a33e26",
)
DARK = Colors(
    "#252628",
    "#1b1c1e",
    "#303134",
    "#414245",
    "#f1f1f0",
    "#afb1b5",
    "#383a3d",
    "#44464a",
    "#f3f3f2",
    "#1b1c1d",
    "#8cbddd",
    "#ffad89",
)


def colors():
    return DARK if QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else LIGHT


# 20-unit line artwork, rendered at twice the logical icon size on high-DPI displays.
PATHS = {
    "prompt": "M3 4h14M3 10h10M3 16h6M13 15l1.5 1.5L18 13",
    "select": "M2.5 7V4.5Q2.5 2.5 4.5 2.5H7M13 2.5h2.5q2 0 2 2V7M2.5 13v2.5q0 2 2 2H7M9 9l8.5 3.4-3.8 1.3-1.3 3.8z",
    "fixed": "M2 5h16v10H2z M7 10h6M10 7v6",
    "timer": "M10 4.5a6.5 6.5 0 1 0 .01 0 M8 1.8h4M10 11l3-3M15 6l1.5-1.5",
    "paste": "M6.5 4H5q-2 0-2 2v10q0 2 2 2h10q2 0 2-2V6q0-2-2-2h-1.5M7 2h6v4H7zM7 10h6M7 13.5h4",
    "model": "M10 2l8 4-8 4-8-4zM2 10l8 4 8-4M2 14l8 4 8-4",
    "options": "M2 6h3m5 0h8M2 14h8m5 0h3M7.5 3.5a2.5 2.5 0 1 0 .01 0M12.5 11.5a2.5 2.5 0 1 0 .01 0",
    "save": "M10 2v10m-4-4 4 4 4-4M3 12v3q0 2 2 2h10q2 0 2-2v-3",
    "copy": "M8 7h8q1.5 0 1.5 1.5v8Q17.5 18 16 18H8q-1.5 0-1.5-1.5v-8Q6.5 7 8 7zM3 13V4q0-2 2-2h8",
    "preview": "M4 3h12q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V5q0-2 2-2zM10 10h5v4h-5z",
    "retry": "M3 7a7.3 7.3 0 1 1 0 6M3 2.5V7h4.5",
    "ask": "M3 3.5h14q1 0 1 1v9q0 1-1 1h-7L5 18v-3.5H3q-1 0-1-1v-9q0-1 1-1zM6 8h8M6 11h5",
    "close": "M5 5l10 10M15 5 5 15",
    "trash": "M3 5h14M8 5V2.5h4V5M5 5l.8 12.5h8.4L15 5M8.5 8.5v5.5m3-5.5v5.5",
    "plus": "M10 3v14M3 10h14",
    "check": "M3 10l5 5 9-10",
    "search": "M8.3 2a6.3 6.3 0 1 0 .01 0M13 13l5 5",
    "eye": "M1.5 10Q10 -2 18.5 10Q10 22 1.5 10zM10 7.5a2.5 2.5 0 1 0 .01 0",
    "eye-off": "M3 3l14 14M4.5 6.5 1.5 10q5.5 7.5 12 5M8 4.5q6-1 10.5 5.5l-2 2.5",
    "lock": "M5 8h10q1.5 0 1.5 1.5V16q0 2-2 2h-9q-2 0-2-2V9.5Q3.5 8 5 8zM6 8V6a4 4 0 0 1 8 0v2M10 12v2",
    "warning": "M10 2a8 8 0 1 0 .01 0M10 6v5m0 3v.1",
    "stop": "M5 5h10v10H5z",
    "keys": "M3 4h14q1.5 0 1.5 1.5v9Q18.5 16 17 16H3q-1.5 0-1.5-1.5v-9Q1.5 4 3 4zM5 8h.1m3.2 0h.1m3.2 0h.1m3.2 0h.1M6 12h8",
}


@lru_cache(maxsize=160)
def glyph(name, color, size=16):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.55" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    renderer = QSvgRenderer(svg.encode())
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as p:
        renderer.render(p)
    pixmap.setDevicePixelRatio(2)
    return pixmap


def label(text, name=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def rule(vertical=False):
    line = QFrame()
    line.setObjectName("rule")
    if vertical:
        line.setFixedSize(1, 17)
    else:
        line.setFixedHeight(1)
    return line


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOption()
        option.initFrom(self)
        option.rect.setRect(self.width() - 20, self.height() // 2 - 5, 10, 10)
        with QPainter(self) as painter:
            self.style().drawPrimitive(QStyle.PE_IndicatorArrowDown, option, painter, self)


class Action(QPushButton):
    def __init__(self, text, name="", symbol="", *, tip=""):
        super().__init__(text)
        self.setObjectName(name)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_MacShowFocusRect, False)
        if tip:
            self.setToolTip(tip)
            if not text:
                self.setAccessibleName(tip)
        self.symbol = symbol
        if symbol:
            self.update_icon()

    def update_icon(self):
        c = colors()
        color = c.on_primary if self.objectName() in ("capture", "primary", "copy") else c.text
        if self.objectName() in ("settings", "icon"):
            color = c.muted
        if self.objectName() == "delete":
            color = c.warning
        size = 17 if self.objectName() in ("icon", "capture", "primary") else 16
        self.setIconSize(QSize(size, size))
        self.setIcon(QIcon(glyph(self.symbol, color, size)))


def stylesheet(c):
    return f"""
    QWidget#main, QDialog, QScrollArea, QWidget#page {{background:{c.surface}; color:{c.text}; border:none;}}
    QLabel, QCheckBox, QPushButton {{color:{c.text}; font-size:13px; background:transparent;}}
    QLabel#title {{font-size:19px; font-weight:650; letter-spacing:-0.55px;}}
    QLabel#heading {{font-size:15px; font-weight:600;}}
    QLabel#caption {{font-weight:550;}}
    QLabel#note, QLabel#size {{font-size:12px; color:{c.muted};}}
    QLabel#warning {{color:{c.warning}; font-size:12px;}}
    QFrame#rule {{background:{c.line}; border:0;}}
    QFrame#side {{background:{c.well};border-right:1px solid {c.line};}}
    QFrame#tabs {{background:{c.well};border-radius:8px;}}
    QPushButton {{padding:6px 10px; border:1px solid transparent; border-radius:6px;}}
    QPushButton#settings {{color:{c.muted};padding:6px 7px;}}
    QPushButton#icon {{padding:6px;}}
    QPushButton#alternate {{background:{c.raised}; border:1px solid {c.line};}}
    QPushButton:hover, QPushButton#alternate:hover {{background:{c.hover}; color:{c.text};}}
    QPushButton:pressed {{background:{c.selected};}}
    QPushButton#capture, QPushButton#primary {{background:{c.primary}; color:{c.on_primary}; border-radius:7px; padding:7px 15px; font-weight:600;}}
    QPushButton#capture:hover, QPushButton#primary:hover {{background:{"#dcdedf" if c is DARK else "#393b3e"};}}
    QPushButton#capture:pressed, QPushButton#primary:pressed {{background:{c.muted};}}
    QPushButton#delete {{color:{c.warning};}}
    QPushButton#tab {{font-size:13px; color:{c.muted};padding:6px 8px;}}
    QPushButton#tab:checked {{color:{c.text}; background:{c.raised};font-weight:600;border:1px solid {c.line};}}
    QPushButton:focus, QPushButton#tab:focus, QPushButton#capture:focus, QPushButton#primary:focus,
    QPushButton#alternate:focus {{border:1px solid {c.focus};}}
    QPushButton:disabled,QPushButton#alternate:disabled {{color:{c.muted};}}
    QPushButton#capture:disabled,QPushButton#primary:disabled {{background:{c.line};color:{c.muted};}}
    QCheckBox {{spacing:6px;}}
    QLineEdit, QComboBox, QPlainTextEdit {{color:{c.text};background:{c.raised};
        font-size:13px;selection-background-color:{c.selected};selection-color:{c.text};
        border:1px solid {c.line};padding:6px 9px; border-radius:6px; min-height:19px;}}
    QLineEdit#destination {{color:{c.muted};font-size:12px;padding:0; background:transparent;border:0;min-height:16px;}}
    QLineEdit:focus, QComboBox:focus {{border-color:{c.focus};}}
    QComboBox QLineEdit, QComboBox QLineEdit:focus {{border:none;padding:0;background:transparent;}}
    QComboBox::drop-down {{border:0; width:26px;}}
    QComboBox QAbstractItemView {{background:{c.raised};color:{c.text};selection-background-color:{c.selected};selection-color:{c.text};}}
    QPlainTextEdit#answer {{font-size:16px; padding:4px 1px; border:none; background:transparent;}}
    QFrame#bar {{background:{c.surface};border:1px solid {c.line};border-radius:10px;}}
    QFrame#bar QPushButton {{padding:6px 8px;}}
    QFrame#bar QPushButton#copy {{background:{c.primary};color:{c.on_primary};padding:6px 11px;font-weight:600;}}
    QFrame#bar QPushButton#copy:hover {{background:{"#dedfe0" if c is DARK else "#393b3e"};}}
    QPlainTextEdit {{background:{c.well}; border:0; padding:9px;}}
    QListWidget {{background:{c.raised};color:{c.text};border:1px solid {c.line};border-radius:7px;outline:0;font-size:13px;}}
    QListWidget::item {{padding:7px;}}
    QListWidget#config {{border:none; background:transparent;}}
    QListWidget#config::item {{border-radius:7px; padding:5px 8px;}}
    QListWidget::item:hover {{background:{c.hover};}}
    QListWidget::item:selected,QListWidget#config::item:selected {{background:{c.selected};color:{c.text};}}
    QScrollBar:vertical {{width:9px;background:transparent; margin:0;}}
    QScrollBar::handle:vertical {{background:{c.line};border-radius:3px;min-height:20px;margin:1px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
    """


class Appearance(QObject):
    """Tie the color-scheme listener to the lifetime of this particular window."""

    def __init__(self, window):
        super().__init__(window)
        QApplication.styleHints().colorSchemeChanged.connect(self.refresh)
        self.refresh()

    @Slot()
    def refresh(self):
        window = self.parent()
        window.setStyleSheet(stylesheet(colors()))
        for item in window.findChildren(Action):
            if item.symbol:
                item.update_icon()
        window.update()
