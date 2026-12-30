"""VividPlayer look and feel: app icon, line icons, dark theme, seek bar, welcome screen."""
import os

from PySide6.QtCore import QByteArray, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPalette, QPen,
    QPixmap, QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSlider, QStyle, QToolButton, QToolTip, QVBoxLayout,
    QWidget,
)

ACCENT = "#7C5CFF"
ACCENT2 = "#22B8F0"

# ---------------------------------------------------------------- app icon
def draw_app_icon(size=1024):
    """Violet→cyan rounded square with a white play symbol and a sparkle (= enhanced)."""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 1024.0
    m = 100 * s
    rect = QRectF(m, m, size - 2 * m, size - 2 * m)
    # soft drop shadow
    for i in range(14):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 7))
        p.drawRoundedRect(rect.adjusted(-i * s, (-i + 18) * s, i * s, (i + 18) * s), 200 * s, 200 * s)
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0.0, QColor("#9B6BFF"))
    g.setColorAt(0.5, QColor("#5B5CF6"))
    g.setColorAt(1.0, QColor("#17C4E8"))
    p.setBrush(QBrush(g))
    p.drawRoundedRect(rect, 185 * s, 185 * s)
    # glossy highlight
    rg = QRadialGradient(QPointF(size * 0.35, size * 0.22), size * 0.6)
    rg.setColorAt(0, QColor(255, 255, 255, 70))
    rg.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(QBrush(rg))
    p.drawRoundedRect(rect, 185 * s, 185 * s)
    # ring
    c = QPointF(size / 2, size / 2)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 60), 22 * s))
    p.drawEllipse(c, 285 * s, 285 * s)
    # rounded play triangle
    tri = QPainterPath()
    cx, cy, r = size / 2 + 30 * s, size / 2, 190 * s
    pts = [QPointF(cx - r * 0.75, cy - r), QPointF(cx + r, cy), QPointF(cx - r * 0.75, cy + r)]
    tri.moveTo(pts[0])
    tri.lineTo(pts[1])
    tri.lineTo(pts[2])
    tri.closeSubpath()
    p.setPen(QPen(QColor(0, 0, 0, 45), 70 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(0, 0, 0, 45))
    p.drawPath(tri.translated(0, 16 * s))
    p.setPen(QPen(QColor("white"), 70 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor("white"))
    p.drawPath(tri)
    # sparkle
    def star(x, y, R):
        path = QPainterPath()
        k = R * 0.22
        path.moveTo(x, y - R)
        path.quadTo(x + k, y - k, x + R, y)
        path.quadTo(x + k, y + k, x, y + R)
        path.quadTo(x - k, y + k, x - R, y)
        path.quadTo(x - k, y - k, x, y - R)
        return path
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    p.drawPath(star(760 * s, 270 * s, 70 * s))
    p.setBrush(QColor(255, 255, 255, 200))
    p.drawPath(star(820 * s, 380 * s, 34 * s))
    p.end()
    return img


def app_icon():
    icon = QIcon()
    for sz in (16, 32, 64, 128, 256, 512):
        icon.addPixmap(QPixmap.fromImage(draw_app_icon(1024).scaled(
            sz, sz, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
    return icon


# ---------------------------------------------------------------- line icons
_S = 'fill="none" stroke="white" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"'
SVG = {
    "play": '<path fill="white" d="M8 5.6v12.8a1.1 1.1 0 0 0 1.7.93l10-6.4a1.1 1.1 0 0 0 0-1.86l-10-6.4A1.1 1.1 0 0 0 8 5.6z"/>',
    "pause": '<rect fill="white" x="6" y="5" width="4.2" height="14" rx="1.3"/><rect fill="white" x="13.8" y="5" width="4.2" height="14" rx="1.3"/>',
    "prev": '<rect fill="white" x="5" y="5.5" width="2.4" height="13" rx="1"/><path fill="white" d="M19 6.6v10.8a1 1 0 0 1-1.6.8l-7.6-5.4a1 1 0 0 1 0-1.6l7.6-5.4a1 1 0 0 1 1.6.8z"/>',
    "next": '<rect fill="white" x="16.6" y="5.5" width="2.4" height="13" rx="1"/><path fill="white" d="M5 6.6v10.8a1 1 0 0 0 1.6.8l7.6-5.4a1 1 0 0 0 0-1.6L6.6 5.8A1 1 0 0 0 5 6.6z"/>',
    "back": f'<path {_S} d="M4 12a8 8 0 1 0 2.4-5.7"/><path {_S} d="M4 4v4.5h4.5"/><text x="12" y="15.4" font-size="7.5" font-family="Arial" font-weight="bold" fill="white" text-anchor="middle">10</text>',
    "fwd": f'<path {_S} d="M20 12a8 8 0 1 1-2.4-5.7"/><path {_S} d="M20 4v4.5h-4.5"/><text x="12" y="15.4" font-size="7.5" font-family="Arial" font-weight="bold" fill="white" text-anchor="middle">10</text>',
    "vol": f'<path fill="white" d="M4 9.2h3.3L12 5.3v13.4l-4.7-3.9H4z"/><path {_S} d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11"/>',
    "mute": f'<path fill="white" d="M4 9.2h3.3L12 5.3v13.4l-4.7-3.9H4z"/><path {_S} d="M16 9.5l5 5M21 9.5l-5 5"/>',
    "cc": f'<rect {_S} x="3" y="5.5" width="18" height="13" rx="3"/><path {_S} d="M10.6 10.3a2.2 2.2 0 1 0 0 3.4M17 10.3a2.2 2.2 0 1 0 0 3.4"/>',
    "sound": f'<path {_S} d="M4 15.5V12a8 8 0 0 1 16 0v3.5"/><rect fill="white" x="3" y="13.5" width="4.6" height="6.5" rx="1.6"/><rect fill="white" x="16.4" y="13.5" width="4.6" height="6.5" rx="1.6"/>',
    "quality": '<path fill="white" d="M11 3.5l1.9 5.2 5.1 1.9-5.1 1.9L11 17.7l-1.9-5.2L4 10.6l5.1-1.9z"/><path fill="white" d="M18.3 14.5l.8 2.1 2.1.8-2.1.8-.8 2.1-.8-2.1-2.1-.8 2.1-.8z"/>',
    "playlist": f'<path {_S} d="M4 6.5h12M4 11.5h12M4 16.5h6.5"/><path fill="white" d="M14.5 13.8v6.4l5.2-3.2z"/>',
    "settings": f'<path {_S} d="M4 7h9M18.5 7H20M4 17h3.5M12 17h8"/><circle {_S} cx="15.8" cy="7" r="2.4"/><circle {_S} cx="9.8" cy="17" r="2.4"/>',
    "fullscreen": f'<path {_S} d="M4 9V5h4M20 9V5h-4M4 15v4h4M20 15v4h-4"/>',
    "unfullscreen": f'<path {_S} d="M8 4v4H4M16 4v4h4M8 20v-4H4M16 20v-4h4"/>',
    "open": f'<path {_S} d="M3.5 7.5a2 2 0 0 1 2-2h3.8l2 2h7.2a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "link": f'<path {_S} d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
}
_cache = {}


def icon(name, color="white", size=48):
    key = (name, color, size)
    if key not in _cache:
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{SVG[name]}</svg>'
        svg = svg.replace("white", color)
        r = QSvgRenderer(QByteArray(svg.encode()))
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        r.render(p)
        p.end()
        _cache[key] = QIcon(pm)
    return _cache[key]


# ---------------------------------------------------------------- theme
STYLE = f"""
QMainWindow, QDialog {{ background: #121318; }}
QToolTip {{ background: #23252e; color: #f2f3f7; border: 1px solid #343846; border-radius: 6px; padding: 5px 8px; }}
QMenu {{ background: #1d1f27; color: #e9ebf2; border: 1px solid #30333f; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px 7px 28px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT}; color: white; }}
QMenu::item:disabled {{ color: #6b7080; }}
QMenu::separator {{ height: 1px; background: #30333f; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 6px; }}
QMenu::item:disabled {{ color: #7d8396; font-size: 11px; font-weight: 600; padding: 6px 14px 2px 14px; }}
QTabWidget::pane {{ border: 1px solid #2a2d38; border-radius: 10px; top: -1px; background: #181a21; }}
QTabBar::tab {{ background: transparent; color: #9aa0b2; padding: 9px 18px; margin-right: 2px; border-radius: 8px; }}
QTabBar::tab:selected {{ background: #262938; color: white; }}
QPushButton {{ background: #262938; color: #eef0f6; border: 1px solid #343846; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: #30344a; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {ACCENT}, stop:1 {ACCENT2});
    border: none; color: white; font-weight: 600; padding: 12px 26px; border-radius: 12px; font-size: 15px; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8d72ff, stop:1 #45c8f6); }}
QPushButton#ghost {{ background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10);
    padding: 12px 20px; border-radius: 12px; font-size: 14px; }}
QPushButton#ghost:hover {{ background: rgba(255,255,255,0.12); }}
QPushButton#recent {{ background: transparent; border: none; text-align: left; padding: 8px 12px; border-radius: 8px; color: #d7dae4; }}
QPushButton#recent:hover {{ background: rgba(255,255,255,0.08); }}
QLineEdit, QComboBox, QKeySequenceEdit {{ background: #1f2129; color: #eef0f6; border: 1px solid #343846; border-radius: 7px; padding: 5px 8px; }}
QComboBox QAbstractItemView {{ background: #1f2129; color: #eef0f6; selection-background-color: {ACCENT}; }}
QTableWidget {{ background: #15171d; color: #e3e5ec; gridline-color: #262935; border: none; }}
QHeaderView::section {{ background: #1c1e26; color: #9aa0b2; border: none; padding: 6px; }}
QCheckBox {{ color: #e3e5ec; spacing: 9px; padding: 4px 0; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid #4a4f60; background: #1f2129; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QLabel {{ color: #e3e5ec; }}
QDockWidget {{ color: #cfd3de; }}
QDockWidget::title {{ background: #17191f; padding: 8px; }}
QListWidget {{ background: #15171d; color: #dfe2ea; border: none; padding: 4px; }}
QListWidget::item {{ padding: 8px; border-radius: 6px; }}
QListWidget::item:selected, QListWidget::item:hover {{ background: #262938; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #3a3e4d; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}

/* overlay controls */
#bottomBar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(0,0,0,0), stop:0.35 rgba(8,9,14,0.70), stop:1 rgba(8,9,14,0.92)); }}
#topBar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(8,9,14,0.85), stop:1 rgba(0,0,0,0)); }}
#bottomBar QToolButton, #topBar QToolButton {{ background: transparent; border: none; border-radius: 9px; color: white; padding: 4px; }}
#bottomBar QToolButton:hover {{ background: rgba(255,255,255,0.14); }}
#bottomBar QToolButton[active="true"] {{ background: rgba(124,92,255,0.45); }}
#bottomBar QToolButton#playBtn {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {ACCENT}, stop:1 {ACCENT2}); border-radius: 23px; }}
#bottomBar QToolButton#playBtn:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8d72ff, stop:1 #45c8f6); }}
#bottomBar QToolButton#textBtn {{ font-weight: 600; font-size: 13px; padding: 4px 8px; }}
#bottomBar QLabel {{ color: #e6e8ef; font-size: 12px; background: transparent; }}
#topBar QLabel#title {{ color: white; font-size: 15px; font-weight: 600; background: transparent; }}
#topBar QLabel#info {{ color: #b6bbca; font-size: 12px; background: transparent; }}
#welcome QLabel {{ background: transparent; }}
#welcome QLabel#appName {{ font-size: 34px; font-weight: 700; color: white; }}
#welcome QLabel#sub {{ font-size: 15px; color: #9aa0b2; }}
#welcome QLabel#hint {{ font-size: 12px; color: #6f7587; }}
#welcome QLabel#recentTitle {{ font-size: 12px; color: #7d8396; font-weight: 600; letter-spacing: 1px; }}

QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,0.22); border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; background: white; border-radius: 7px; }}
QSlider#seek::groove:horizontal {{ height: 5px; border-radius: 2px; }}
QSlider#seek:hover::groove:horizontal {{ height: 8px; border-radius: 4px; }}
QSlider#seek:hover::sub-page:horizontal {{ border-radius: 4px; }}
QSlider#seek::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }}
"""


def apply_theme(app):
    app.setStyle("Fusion")
    app.styleHints().setShowShortcutsInContextMenus(True)
    import tempfile
    check = os.path.join(tempfile.gettempdir(), "vividplayer_check.svg")
    with open(check, "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5" '
                'fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pal = QPalette()
    for role, col in ((QPalette.Window, "#121318"), (QPalette.WindowText, "#e8eaf0"),
                      (QPalette.Base, "#1b1d24"), (QPalette.AlternateBase, "#20232b"),
                      (QPalette.Text, "#e8eaf0"), (QPalette.Button, "#262938"),
                      (QPalette.ButtonText, "#eef0f6"), (QPalette.Highlight, ACCENT),
                      (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#23252e"),
                      (QPalette.ToolTipText, "#f2f3f7"), (QPalette.PlaceholderText, "#6f7587")):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(STYLE + "QCheckBox::indicator:checked, QMenu::indicator:checked { image: url(%s); }"
                      % check.replace("\\", "/"))


# ---------------------------------------------------------------- widgets
def tool_button(name, tip, slot, size=38, icon_size=22, obj=None):
    b = QToolButton()
    b.setIcon(icon(name))
    b.setIconSize(QSize(icon_size, icon_size))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setFocusPolicy(Qt.NoFocus)
    b.setCursor(Qt.PointingHandCursor)
    if obj:
        b.setObjectName(obj)
    b.clicked.connect(slot)
    return b


class SeekSlider(QSlider):
    """Click anywhere to jump; hover shows the time at that point."""
    jumped = Signal(int)

    def __init__(self, duration_fn, fmt):
        super().__init__(Qt.Horizontal)
        self.setObjectName("seek")
        self.setRange(0, 10000)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.duration_fn, self.fmt = duration_fn, fmt

    def _value_at(self, x):
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(x) - 8, max(1, self.width() - 16))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            v = self._value_at(e.position().x())
            self.setValue(v)
            self.jumped.emit(v)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        dur = self.duration_fn()
        if dur:
            v = self._value_at(e.position().x())
            QToolTip.showText(e.globalPosition().toPoint() - QPoint(0, 46),
                              self.fmt(dur * v / 10000), self)
        super().mouseMoveEvent(e)


class Welcome(QWidget):
    """Start screen shown when nothing is playing."""

    def __init__(self, on_open, on_folder, on_url, on_recent, shortcut_hint):
        super().__init__()
        self.setObjectName("welcome")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("#welcome{background: qradialgradient(cx:0.5, cy:0.35, radius:0.9, "
                           "fx:0.5, fy:0.35, stop:0 #1f1d3a, stop:0.6 #121318, stop:1 #0c0d11);}")
        self.on_recent = on_recent
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(QPixmap.fromImage(draw_app_icon(1024)).scaled(
            132, 132, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        name = QLabel("VividPlayer")
        name.setObjectName("appName")
        name.setAlignment(Qt.AlignCenter)
        sub = QLabel("Drop a video anywhere in this window, or")
        sub.setObjectName("sub")
        sub.setAlignment(Qt.AlignCenter)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addStretch(1)
        b = QPushButton("  Open Video")
        b.setObjectName("primary")
        b.setIcon(icon("play"))
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(on_open)
        row.addWidget(b)
        for text, ic, fn in (("  Open Folder", "open", on_folder), ("  Stream URL", "link", on_url)):
            g = QPushButton(text)
            g.setObjectName("ghost")
            g.setIcon(icon(ic))
            g.setCursor(Qt.PointingHandCursor)
            g.clicked.connect(fn)
            row.addWidget(g)
        row.addStretch(1)
        for wdg in (logo, name, sub):
            v.addWidget(wdg)
        v.addSpacing(8)
        v.addLayout(row)
        v.addSpacing(24)
        self.recent_title = QLabel("RECENT")
        self.recent_title.setObjectName("recentTitle")
        self.recent_title.setAlignment(Qt.AlignCenter)
        v.addWidget(self.recent_title)
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(2)
        holder = QWidget()
        holder.setFixedWidth(460)
        holder.setLayout(self.recent_box)
        v.addWidget(holder, 0, Qt.AlignHCenter)
        v.addSpacing(18)
        self.hint = QLabel(shortcut_hint)
        self.hint.setObjectName("hint")
        self.hint.setAlignment(Qt.AlignCenter)
        v.addWidget(self.hint)

    def set_recent(self, files):
        while self.recent_box.count():
            w = self.recent_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        files = [f for f in files if f][:5]
        self.recent_title.setVisible(bool(files))
        for f in files:
            name = os.path.basename(f) or f
            b = QPushButton(f"▸  {name}")
            b.setObjectName("recent")
            b.setToolTip(f)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=f: self.on_recent(f))
            self.recent_box.addWidget(b)
