"""VividPlayer: a cross-platform (macOS / Windows) video player.

Playback engine: libmpv (FFmpeg-based), so it plays almost every container and
codec: MP4, MKV, AVI, MOV, WEBM, FLV, WMV, MPEG-TS, M2TS, VOB, OGV, 3GP, RMVB,
HEVC/H.265, AV1, VP9, ProRes, DNxHD and more. Files are opened read-only and
are never modified. Resume positions and screenshots go to separate folders.
"""
import ctypes
import locale
import os
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QOpenGLContext
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDockWidget,
    QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QKeySequenceEdit, QLabel,
    QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QToolButton, QPushButton, QSlider,
    QTabWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

# Help the mpv Python binding find libmpv on macOS (Homebrew) and Windows (next to the exe).
if sys.platform == "darwin":
    for d in (getattr(sys, "_MEIPASS", ""), "/opt/homebrew/lib", "/usr/local/lib"):
        if os.path.isdir(d):
            os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = d + ":" + os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "")
elif sys.platform == "win32":
    here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    os.environ["PATH"] = here + os.pathsep + os.environ.get("PATH", "")
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(here)

import mpv  # noqa: E402  (must come after the library path setup)

import ui  # noqa: E402

APP = "VividPlayer"
__version__ = "1.0.0"

# Real-time audio clarity filters (FFmpeg filters run by mpv; the file itself is never touched).
AUDIO_FX = [
    # label, menu text, shortcut, filter chain
    ("denoise", "Noise Reduction (hiss, hum, background noise)", "Shift+N",
     "highpass=f=60,afftdn=nr=12:nf=-30:tn=1"),
    ("voice", "Voice Boost (clearer dialogue)", "Shift+V",
     "highpass=f=90,equalizer=f=250:t=q:w=1:g=-3,equalizer=f=3000:t=q:w=1.2:g=5,"
     "equalizer=f=6000:t=q:w=1:g=2"),
    ("level", "Volume Leveler (quiet voices louder, loud scenes softer)", "Shift+E",
     "dynaudnorm=f=200:g=11:p=0.9:m=8"),
    ("bass", "Bass Boost", "Shift+B", "bass=g=6:f=110"),
    ("treble", "Treble / Detail Boost", "Shift+D", "treble=g=4:f=4500"),
    ("limiter", "Anti-Distortion Limiter (stops crackle when loud)", "Shift+C",
     "alimiter=limit=0.95:attack=5:release=50:level=false"),
]
VIDEO_EXTS = (
    "mp4 m4v mkv mk3d avi mov qt webm flv f4v wmv asf mpg mpeg mpe m1v m2v mp2 "
    "ts mts m2ts tp trp vob ogv ogm ogg 3gp 3g2 rm rmvb divx xvid dv mxf nut "
    "y4m hevc h264 h265 264 265 av1 ivf yuv bik gif webp amv dat evo nsv roq "
    "swf vro wtv dvr-ms mp3 m4a aac flac wav opus wma ac3 dts mka ape alac"
).split()
SUB_EXTS = "srt ass ssa sub idx vtt sup smi txt".split()

DATA_DIR = Path.home() / (".vividplayer" if sys.platform != "win32" else "VividPlayer")
WATCH_LATER = DATA_DIR / "resume"
SHOTS = Path.home() / "Pictures" / "VividPlayer Screenshots"


def fmt_time(sec):
    if sec is None:
        return "--:--"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class VideoWidget(QOpenGLWidget):
    """Draws mpv's frames with the libmpv OpenGL render API (works on macOS and Windows)."""
    frame_ready = Signal()
    gl_ready = Signal()
    double_clicked = Signal()
    mouse_moved = Signal()
    wheel = Signal(int)

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.player = player
        self.ctx = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.frame_ready.connect(self.update, Qt.QueuedConnection)
        self._proc = mpv.MpvGlGetProcAddressFn(self._get_proc_address)

    @staticmethod
    def _get_proc_address(_, name):
        ctx = QOpenGLContext.currentContext()
        addr = ctx.getProcAddress(QByteArray(name))
        return ctypes.cast(int(addr), ctypes.c_void_p).value if addr else 0

    def initializeGL(self):
        self.ctx = mpv.MpvRenderContext(
            self.player, "opengl", opengl_init_params={"get_proc_address": self._proc})
        self.ctx.update_cb = self.frame_ready.emit
        self.gl_ready.emit()

    def paintGL(self):
        if not self.ctx:
            return
        r = self.devicePixelRatioF()
        self.ctx.render(flip_y=True, opengl_fbo={
            "w": int(self.width() * r), "h": int(self.height() * r),
            "fbo": self.defaultFramebufferObject()})

    def shutdown(self):
        if self.ctx:
            self.makeCurrent()
            self.ctx.free()
            self.ctx = None

    def mouseDoubleClickEvent(self, e):
        self.double_clicked.emit()

    def mouseMoveEvent(self, e):
        self.mouse_moved.emit()
        super().mouseMoveEvent(e)

    def wheelEvent(self, e):
        self.wheel.emit(1 if e.angleDelta().y() > 0 else -1)


class _LazyAction:
    """Looks up a menu action by id when a tooltip is refreshed (menus are built after controls)."""

    def __init__(self, win, aid):
        self.win, self.aid = win, aid

    def shortcuts(self):
        a = self.win._action(self.aid)
        return a.shortcuts() if a else []


class Player(QMainWindow):
    def __init__(self, files, settings=None):
        super().__init__()
        self.settings = settings or QSettings(APP, APP)
        WATCH_LATER.mkdir(parents=True, exist_ok=True)
        self.shots_dir().mkdir(parents=True, exist_ok=True)
        locale.setlocale(locale.LC_NUMERIC, "C")  # libmpv requires this

        self.mpv = mpv.MPV(
            vo="libmpv", hwdec="auto-safe" if self.setting("video/hwdec", True) else "no", keep_open="yes", idle="yes",
            osd_level=1, osd_duration=1200, volume_max=200,
            save_position_on_quit="yes" if self.setting("general/resume", True) else "no",
            resume_playback="yes" if self.setting("general/resume", True) else "no",
            watch_later_directory=str(WATCH_LATER),
            screenshot_directory=str(self.shots_dir()),
            screenshot_format=str(self.settings.value("general/shot_format", "png")),
            sub_auto="fuzzy", audio_file_auto="fuzzy", input_default_bindings="no",
            ytdl="no", demuxer_max_bytes="300MiB", cache="auto",
            # --- Quality: never re-encode; display decoded frames with the best scalers ---
            scale="ewa_lanczossharp", cscale="ewa_lanczossharp", dscale="mitchell",
            correct_downscaling="yes", linear_downscaling="yes", sigmoid_upscaling="yes",
            dither_depth="auto", deband="no", tone_mapping="auto", hdr_compute_peak="yes",
            target_colorspace_hint="yes", video_sync="display-resample",
        )
        self.mpv.volume = float(self.settings.value("volume", 100))

        self.setWindowTitle(APP)
        self.resize(1180, 720)
        self.setMinimumSize(720, 440)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self.video = VideoWidget(self.mpv, self)
        self.video.double_clicked.connect(self.toggle_fullscreen)
        self.video.wheel.connect(lambda d: self.change_volume(5 * d))

        # Stage: video fills the window; top bar, bottom controls and the start screen float on top.
        self.stage = QWidget()
        self.stage.setObjectName("stage")
        self.stage.setStyleSheet("#stage{background:#000}")
        self.video.setParent(self.stage)
        self._build_controls()
        self.welcome = ui.Welcome(self.open_dialog, self.open_folder, self.open_url,
                                  lambda f: self.open_paths([f]), "")
        self.welcome.setParent(self.stage)
        self.stage.resizeEvent = lambda e: self._layout_stage()
        self.setCentralWidget(self.stage)
        QApplication.instance().installEventFilter(self)

        self._build_playlist_dock()
        self._build_menus()
        # restore saved settings
        saved = self.settings.value("audio_fx") or []
        saved = [saved] if isinstance(saved, str) else saved
        for l in saved:
            if l in self.fx_actions:
                self.fx_actions[l].setChecked(True)
        if saved:
            self.apply_fx(quiet=True)
        self.hq.setChecked(self.setting("video/hq", True))
        self.deband.setChecked(self.setting("video/deband", False))
        self.interp.setChecked(self.setting("video/interp", False))
        self.deint.setChecked(self.setting("video/deint", False))
        self.hwdec_act.setChecked(self.setting("video/hwdec", True))
        self.sharpen = float(self.settings.value("video/sharpen", 0.0))
        self.apply_video_settings(quiet=True)
        self._update_tips()
        self.welcome.set_recent(self._recent_list())

        self.hide_timer = QTimer(self, singleShot=True, interval=2500, timeout=self.hide_overlay)
        self.poll = QTimer(self, interval=200, timeout=self.refresh_ui)
        self.poll.start()
        self._seeking = False

        # Video output needs the GL surface first; open launch files once it exists.
        self._pending = files
        self.video.gl_ready.connect(self._open_pending)

    def _open_pending(self):
        if self._pending:
            files, self._pending = self._pending, None
            self.open_paths(files)

    # ---------- UI ----------
    def _layout_stage(self):
        r = self.stage.rect()
        self.video.setGeometry(r)
        self.welcome.setGeometry(r)
        th = 64
        self.top_bar.setGeometry(0, 0, r.width(), th)
        bh = self.controls.sizeHint().height() + 26
        self.controls.setGeometry(0, r.height() - bh, r.width(), bh)
        self.top_bar.raise_()
        self.controls.raise_()

    def _tb(self, name, tip, slot, action=None, **kw):
        b = ui.tool_button(name, tip, slot, **kw)
        self._tips.append((b, tip, action))
        return b

    def _update_tips(self):
        """Tooltips show the current (possibly customised) shortcut."""
        for b, tip, action in self._tips:
            keys = action.shortcuts() if action else []
            b.setToolTip(f"{tip}   ({keys[0].toString(QKeySequence.NativeText)})" if keys else tip)
        hint_keys = [(self._action("Keyboard Shortcuts"), "all shortcuts"), (self._action("Settings…"), "settings")]
        self.welcome.hint.setText("   ·   ".join(
            f"{a.shortcuts()[0].toString(QKeySequence.NativeText)}  {t}" for a, t in hint_keys if a and a.shortcuts()))

    def _action(self, aid):
        return next((a for a in getattr(self, "key_actions", []) if a.property("aid") == aid), None)

    def _build_controls(self):
        self._tips = []
        A = lambda aid: (lambda: self._action(aid))  # resolve after menus exist

        # top bar: title + media info
        self.top_bar = QWidget(self.stage)
        self.top_bar.setObjectName("topBar")
        self.top_bar.setAttribute(Qt.WA_StyledBackground, True)
        tl = QHBoxLayout(self.top_bar)
        tl.setContentsMargins(18, 10, 18, 18)
        self.title_label = QLabel("")
        self.title_label.setObjectName("title")
        self.status = QLabel("")
        self.status.setObjectName("info")
        tl.addWidget(self.title_label, 1)
        tl.addWidget(self.status)

        # bottom bar
        self.controls = QWidget(self.stage)
        self.controls.setObjectName("bottomBar")
        self.controls.setAttribute(Qt.WA_StyledBackground, True)
        v = QVBoxLayout(self.controls)
        v.setContentsMargins(18, 26, 18, 12)
        v.setSpacing(6)

        row1 = QHBoxLayout()
        row1.setSpacing(12)
        self.pos_label = QLabel("0:00")
        self.dur_label = QLabel("0:00")
        self.dur_label.setCursor(Qt.PointingHandCursor)
        self.dur_label.setToolTip("Click to show time remaining")
        self.dur_label.mousePressEvent = lambda e: self._toggle_remaining()
        self._show_remaining = self.setting("ui/remaining", False)
        self.seek = ui.SeekSlider(lambda: self.mpv.duration, fmt_time)
        self.seek.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek.sliderReleased.connect(self.on_seek_release)
        self.seek.sliderMoved.connect(self.on_seek_move)
        self.seek.jumped.connect(self.on_seek_move)
        row1.addWidget(self.pos_label)
        row1.addWidget(self.seek, 1)
        row1.addWidget(self.dur_label)

        row2 = QHBoxLayout()
        row2.setSpacing(4)
        self.play_btn = self._tb("play", "Play / Pause", self.toggle_pause, None, size=46, icon_size=24, obj="playBtn")
        self._tips[-1] = (self.play_btn, "Play / Pause", None)
        for name, tip, slot, aid in (
                ("prev", "Previous file", lambda: self.cmd("playlist-prev"), "Previous File"),
                ("back", "Back 10 seconds", lambda: self.seek_rel(-10), "Seek Back 10s")):
            row2.addWidget(self._tb(name, tip, slot, None))
            self._tips[-1] = (self._tips[-1][0], tip, aid)
        row2.addSpacing(4)
        row2.addWidget(self.play_btn)
        row2.addSpacing(4)
        for name, tip, slot, aid in (
                ("fwd", "Forward 10 seconds", lambda: self.seek_rel(10), "Seek Forward 10s"),
                ("next", "Next file", lambda: self.cmd("playlist-next"), "Next File")):
            row2.addWidget(self._tb(name, tip, slot, None))
            self._tips[-1] = (self._tips[-1][0], tip, aid)
        row2.addSpacing(14)
        self.mute_btn = self._tb("vol", "Mute", self.toggle_mute, None)
        self._tips[-1] = (self.mute_btn, "Mute", "Mute")
        row2.addWidget(self.mute_btn)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 200)
        self.vol.setFixedWidth(100)
        self.vol.setFocusPolicy(Qt.NoFocus)
        self.vol.setCursor(Qt.PointingHandCursor)
        self.vol.valueChanged.connect(self._vol_changed)
        row2.addWidget(self.vol)
        self.vol_label = QLabel("100%")
        self.vol_label.setFixedWidth(40)
        row2.addWidget(self.vol_label)
        row2.addStretch(1)

        self.speed_btn = QToolButton()
        self.speed_btn.setObjectName("textBtn")
        self.speed_btn.setText("1×")
        self.speed_btn.setFixedHeight(38)
        self.speed_btn.setMinimumWidth(46)
        self.speed_btn.setFocusPolicy(Qt.NoFocus)
        self.speed_btn.setCursor(Qt.PointingHandCursor)
        self.speed_btn.clicked.connect(lambda: self._popup(self.speed_btn, self._speed_menu()))
        self._tips.append((self.speed_btn, "Playback speed", "Faster"))
        row2.addWidget(self.speed_btn)
        self.cc_btn = self._tb("cc", "Subtitles", lambda: self._popup(self.cc_btn, self._cc_menu()))
        self._tips[-1] = (self.cc_btn, "Subtitles", "Next Subtitle Track")
        self.sound_btn = self._tb("sound", "Audio & Clear Sound", lambda: self._popup(self.sound_btn, self._sound_menu()))
        self._tips[-1] = (self.sound_btn, "Audio & Clear Sound", "Clear Sound Preset")
        self.quality_btn = self._tb("quality", "Picture quality", lambda: self._popup(self.quality_btn, self._quality_menu()))
        self._tips[-1] = (self.quality_btn, "Picture quality", None)
        self.list_btn = self._tb("playlist", "Playlist", self.toggle_playlist)
        self._tips[-1] = (self.list_btn, "Playlist", "Show / Hide Playlist")
        self.settings_btn = self._tb("settings", "Settings", self.open_settings)
        self._tips[-1] = (self.settings_btn, "Settings", "Settings…")
        self.fs_btn = self._tb("fullscreen", "Fullscreen", self.toggle_fullscreen)
        self._tips[-1] = (self.fs_btn, "Fullscreen", "Fullscreen")
        for b in (self.cc_btn, self.sound_btn, self.quality_btn, self.list_btn, self.settings_btn, self.fs_btn):
            row2.addWidget(b)
        # map aid strings to live actions when tooltips refresh
        self._tips = [(b, t, a if (a is None or not isinstance(a, str)) else _LazyAction(self, a)) for b, t, a in self._tips]
        v.addLayout(row1)
        v.addLayout(row2)

    def _vol_changed(self, x):
        self.mpv.volume = float(x)
        self.vol_label.setText(f"{x}%")

    def _toggle_remaining(self):
        self._show_remaining = not self._show_remaining
        self.settings.setValue("ui/remaining", self._show_remaining)
        self.refresh_ui()

    def _popup(self, btn, menu):
        self._menu_open = True
        h = menu.sizeHint().height()
        pos = btn.mapToGlobal(QPoint(btn.width() // 2 - menu.sizeHint().width() // 2, -h - 8))
        menu.exec(pos)
        self._menu_open = False
        self.on_mouse_activity()

    @staticmethod
    def _header(menu, text):
        if menu.actions():
            menu.addSeparator()
        a = menu.addAction(text.upper())
        a.setEnabled(False)

    def _speed_menu(self):
        m = QMenu(self)
        self._header(m, "Speed")
        cur = self.mpv.speed or 1.0
        for sp in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 3.0):
            a = m.addAction(("Normal" if sp == 1 else f"{sp:g}×"))
            a.setCheckable(True)
            a.setChecked(abs(cur - sp) < 0.01)
            a.triggered.connect(lambda _=False, sp=sp: setattr(self.mpv, "speed", sp))
        return m

    def _tracks(self, kind):
        try:
            return [t for t in (self.mpv.track_list or []) if t.get("type") == kind]
        except Exception:
            return []

    def _track_name(self, t):
        parts = [t.get("title"), (t.get("lang") or "").upper() or None, t.get("codec"),
                 "external" if t.get("external") else None]
        return " · ".join(p for p in parts if p) or f"Track {t.get('id')}"

    def _cc_menu(self):
        m = QMenu(self)
        self._header(m, "Subtitles")
        subs = self._tracks("sub")
        off = m.addAction("Off")
        off.setCheckable(True)
        off.setChecked(not any(t.get("selected") for t in subs))
        off.triggered.connect(lambda: setattr(self.mpv, "sid", "no"))
        for t in subs:
            a = m.addAction(self._track_name(t))
            a.setCheckable(True)
            a.setChecked(bool(t.get("selected")))
            a.triggered.connect(lambda _=False, i=t["id"]: setattr(self.mpv, "sid", i))
        m.addSeparator()
        for aid in ("Load Subtitle File…", "Bigger Subtitles", "Smaller Subtitles",
                    "Subtitle Delay +100ms", "Subtitle Delay −100ms"):
            m.addAction(self._action(aid))
        return m

    def _sound_menu(self):
        m = QMenu(self)
        tracks = self._tracks("audio")
        if len(tracks) > 1:
            self._header(m, "Audio track")
            for t in tracks:
                a = m.addAction(self._track_name(t))
                a.setCheckable(True)
                a.setChecked(bool(t.get("selected")))
                a.triggered.connect(lambda _=False, i=t["id"]: setattr(self.mpv, "aid", i))
        self._header(m, "Clear Sound")
        m.addAction(self._action("Clear Sound Preset"))
        for a in self.fx_actions.values():
            m.addAction(a)
        m.addAction(self._action("Turn All Off (original sound)"))
        return m

    def _quality_menu(self):
        m = QMenu(self)
        self._header(m, "Picture")
        for a in (self.hq, self.deband, self.interp, self.deint, self.hwdec_act):
            m.addAction(a)
        sm = m.addMenu("Sharpen")
        for name, lv in zip(("Off", "Low", "Medium", "High"), self.SHARPEN_LEVELS):
            a = sm.addAction(name)
            a.setCheckable(True)
            a.setChecked(abs(self.sharpen - lv) < 0.01)
            a.triggered.connect(lambda _=False, lv=lv: (setattr(self, "sharpen", lv), self.apply_video_settings()))
        m.addSeparator()
        for aid in ("Brightness +", "Contrast +", "Saturation +", "Reset Video (zoom, rotation, aspect, colours)",
                    "Media Info / Stats"):
            m.addAction(self._action(aid))
        return m

    def _build_playlist_dock(self):
        self.dock = QDockWidget("Playlist", self)
        self.dock.setFocusPolicy(Qt.NoFocus)
        self.plist = QListWidget()
        self.plist.setFocusPolicy(Qt.NoFocus)
        self.plist.itemDoubleClicked.connect(lambda it: setattr(self.mpv, "playlist_pos", self.plist.row(it)))
        self.dock.setWidget(self.plist)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock)
        self.dock.hide()
        self._plist_sig = None

    def _act(self, menu, text, keys, slot, checkable=False, aid=None):
        """Create a menu action. `aid` is a stable id used to store custom shortcuts."""
        a = QAction(text, self)
        defaults = [k for k in (keys if isinstance(keys, list) else [keys]) if k]
        a.setProperty("aid", aid or text)
        a.setProperty("menu", menu.title().replace("&", ""))
        a.setProperty("defaults", defaults)
        a.setShortcuts([QKeySequence(k) for k in defaults])
        a.setShortcutContext(Qt.WindowShortcut)
        a.setShortcutVisibleInContextMenu(True)  # show keys in the control-bar popups too
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        menu.addAction(a)
        self.addAction(a)  # keeps shortcuts alive when the menu bar is hidden (fullscreen)
        self.key_actions.append(a)
        return a

    def _build_menus(self):
        """Shortcuts: simple keys for player controls (same on Mac and Windows).
        "Ctrl" is shown and works as Command (⌘) on Mac; it is only used for standard
        app commands (open, quit, settings). No Option/Alt combos (unreliable on Mac)."""
        self.key_actions = []
        mb = self.menuBar()
        m = mb.addMenu("&File")
        self._act(m, "Open Files…", "Ctrl+O", self.open_dialog)
        self._act(m, "Open Folder…", "Ctrl+Shift+O", self.open_folder)
        self._act(m, "Open URL / Stream…", "Ctrl+U", self.open_url)
        self.recent_menu = m.addMenu("Open Recent")
        self._fill_recent()
        m.addSeparator()
        self._act(m, "Load Subtitle File…", "Ctrl+S", self.load_sub)
        self._act(m, "Load External Audio Track…", "Ctrl+Shift+A", self.load_audio)
        m.addSeparator()
        self._act(m, "Take Screenshot", "S", lambda: self.cmd("screenshot", osd="Screenshot saved"))
        self._act(m, "Screenshot Without Subtitles", "Shift+S", lambda: self.cmd("screenshot", "video", osd="Screenshot saved"))
        self._act(m, "Open Screenshots Folder", None, lambda: self.reveal(self.shots_dir()))
        m.addSeparator()
        pref = self._act(m, "Settings…", "Ctrl+,", self.open_settings)
        pref.setMenuRole(QAction.PreferencesRole)  # Mac: VividPlayer menu → Settings… (⌘,)
        quit_ = self._act(m, "Quit", "Ctrl+Q", self.close)
        quit_.setMenuRole(QAction.QuitRole)

        m = mb.addMenu("&Playback")
        self._act(m, "Play / Pause", ["Space", "K", "Media Play"], self.toggle_pause)
        self._act(m, "Stop", "Shift+Space", self.stop)
        m.addSeparator()
        self._act(m, "Seek Forward 5s", "Right", lambda: self.seek_rel(5))
        self._act(m, "Seek Back 5s", "Left", lambda: self.seek_rel(-5))
        self._act(m, "Seek Forward 10s", "L", lambda: self.seek_rel(10))
        self._act(m, "Seek Back 10s", "J", lambda: self.seek_rel(-10))
        self._act(m, "Seek Forward 60s", "Shift+Right", lambda: self.seek_rel(60))
        self._act(m, "Seek Back 60s", "Shift+Left", lambda: self.seek_rel(-60))
        self._act(m, "Next Frame", ".", lambda: self.cmd("frame-step"))
        self._act(m, "Previous Frame", ",", lambda: self.cmd("frame-back-step"))
        self._act(m, "Jump to Start", "Home", lambda: self.seek_abs_pct(0))
        jm = m.addMenu("Jump to 0–90%")
        for i in range(10):
            self._act(jm, f"{i * 10}%", str(i), lambda _=False, p=i * 10: self.seek_abs_pct(p),
                      aid=f"Jump to {i * 10}%")
        self._act(m, "Go to Time…", "G", self.goto_time)
        m.addSeparator()
        self._act(m, "Next Chapter", "PgDown", lambda: self.cmd("add", "chapter", "1"))
        self._act(m, "Previous Chapter", "PgUp", lambda: self.cmd("add", "chapter", "-1"))
        m.addSeparator()
        self._act(m, "Faster", "]", lambda: self.cmd("multiply", "speed", "1.1"))
        self._act(m, "Slower", "[", lambda: self.cmd("multiply", "speed", str(1 / 1.1)))
        self._act(m, "Reset Speed", "Backspace", lambda: setattr(self.mpv, "speed", 1.0))
        m.addSeparator()
        self._act(m, "A-B Loop (set A, set B, clear)", "Shift+L", lambda: self.cmd("ab-loop"))
        self._act(m, "Loop Current File", "O", lambda: self.cmd("cycle-values", "loop-file", "inf", "no", osd="Loop file toggled"))
        self._act(m, "Loop Playlist", "Shift+P", lambda: self.cmd("cycle-values", "loop-playlist", "inf", "no", osd="Loop playlist toggled"))

        m = mb.addMenu("&Video")
        self._act(m, "Fullscreen", ["F", "Return", "Enter"], self.toggle_fullscreen)
        self._act(m, "Exit Fullscreen", "Esc", self.exit_fullscreen)
        self.ontop = self._act(m, "Always on Top", "T", self.toggle_on_top, checkable=True)
        m.addSeparator()
        self._act(m, "Cycle Aspect Ratio", "Shift+A", lambda: self.cmd(
            "cycle-values", "video-aspect-override", "16:9", "4:3", "2.35:1", "1:1", "-1"))
        self._act(m, "Rotate 90°", "R", lambda: self.cmd("cycle-values", "video-rotate", "90", "180", "270", "0"))
        self._act(m, "Zoom In", ["=", "+"], lambda: self.cmd("add", "video-zoom", "0.1"))
        self._act(m, "Zoom Out", "-", lambda: self.cmd("add", "video-zoom", "-0.1"))
        self._act(m, "Reset Video (zoom, rotation, aspect, colours)", "Shift+Backspace", self.reset_all_video)
        m.addSeparator()
        self._act(m, "Brightness +", "W", lambda: self.adjust("brightness", 2))
        self._act(m, "Brightness −", "Shift+W", lambda: self.adjust("brightness", -2))
        self._act(m, "Contrast +", "Y", lambda: self.adjust("contrast", 2))
        self._act(m, "Contrast −", "Shift+Y", lambda: self.adjust("contrast", -2))
        self._act(m, "Saturation +", "U", lambda: self.adjust("saturation", 2))
        self._act(m, "Saturation −", "Shift+U", lambda: self.adjust("saturation", -2))
        self._act(m, "Reset Colours", None, self.reset_picture)
        m.addSeparator()
        self.deint = self._act(m, "Deinterlace", "D", self.apply_video_settings, checkable=True)
        self.hwdec_act = self._act(m, "Hardware Decoding", "Shift+H", self.apply_video_settings, checkable=True)
        m.addSeparator()
        q = m.addMenu("Enhance Quality")
        self.hq = self._act(q, "High-Quality Scaling", "Shift+Q", self.apply_video_settings, checkable=True)
        self.deband = self._act(q, "Deband (removes colour banding)", "Shift+K", self.apply_video_settings, checkable=True)
        self.interp = self._act(q, "Smooth Motion (frame interpolation)", "Shift+M", self.apply_video_settings, checkable=True)
        self._act(q, "Sharpen (cycle off / low / medium / high)", "Shift+I", self.cycle_sharpen)
        self._act(m, "Media Info / Stats", "I", lambda: self.cmd("script-binding", "stats/display-stats-toggle"))

        m = mb.addMenu("&Audio")
        self._act(m, "Volume Up", ["Up", "Volume Up"], lambda: self.change_volume(5))
        self._act(m, "Volume Down", ["Down", "Volume Down"], lambda: self.change_volume(-5))
        self._act(m, "Mute", ["M", "Volume Mute"], self.toggle_mute)
        self._act(m, "Next Audio Track", "A", lambda: self.cmd("cycle", "audio"))
        self._act(m, "Audio Delay +100ms", "Shift+X", lambda: self.cmd("add", "audio-delay", "0.1"))
        self._act(m, "Audio Delay −100ms", "Shift+Z", lambda: self.cmd("add", "audio-delay", "-0.1"))
        self._act(m, "Reset Audio Delay", None, lambda: setattr(self.mpv, "audio_delay", 0.0))

        cs = m.addMenu("Clear Sound")
        self.fx_actions = {}
        self._act(cs, "Clear Sound Preset On/Off (noise + voice + leveler + limiter)", "E",
                  self.clear_sound_preset, aid="Clear Sound Preset")
        cs.addSeparator()
        for label, text, key, _ in AUDIO_FX:
            self.fx_actions[label] = self._act(cs, text, key, self.apply_fx, checkable=True, aid="fx:" + label)
        cs.addSeparator()
        self._act(cs, "Turn All Off (original sound)", "Shift+O", self.fx_all_off)

        m = mb.addMenu("S&ubtitles")
        self._act(m, "Next Subtitle Track", "C", lambda: self.cmd("cycle", "sub"))
        self._act(m, "Show / Hide Subtitles", "V", lambda: self.cmd("cycle", "sub-visibility"))
        self._act(m, "Subtitle Delay +100ms", "X", lambda: self.cmd("add", "sub-delay", "0.1"))
        self._act(m, "Subtitle Delay −100ms", "Z", lambda: self.cmd("add", "sub-delay", "-0.1"))
        self._act(m, "Bigger Subtitles", "Shift+G", lambda: self.cmd("add", "sub-scale", "0.1"))
        self._act(m, "Smaller Subtitles", "Shift+F", lambda: self.cmd("add", "sub-scale", "-0.1"))
        self._act(m, "Move Subtitles Up", "Shift+R", lambda: self.cmd("add", "sub-pos", "-1"))
        self._act(m, "Move Subtitles Down", "Shift+T", lambda: self.cmd("add", "sub-pos", "1"))

        m = mb.addMenu("Play&list")
        self._act(m, "Show / Hide Playlist", "P", self.toggle_playlist)
        self._act(m, "Next File", ["N", "Media Next"], lambda: self.cmd("playlist-next"))
        self._act(m, "Previous File", ["B", "Media Previous"], lambda: self.cmd("playlist-prev"))
        self._act(m, "Shuffle", None, lambda: self.cmd("playlist-shuffle", osd="Shuffled"))
        self._act(m, "Clear Playlist", None, lambda: self.cmd("playlist-clear"))

        m = mb.addMenu("&Help")
        self._act(m, "Keyboard Shortcuts", ["H", "F1", "?"], self.show_shortcuts)
        about = self._act(m, "About VividPlayer", None, lambda: QMessageBox.about(
            self, APP, f"<b>{APP}</b> {__version__}<br>Engine: libmpv {self.mpv.mpv_version}<br>"
                       "Files are opened read-only and never modified."))
        about.setMenuRole(QAction.AboutRole)

        self.load_custom_shortcuts()

    # ---------- shortcut storage ----------
    def load_custom_shortcuts(self):
        for a in self.key_actions:
            saved = self.settings.value("shortcuts/" + a.property("aid"))
            if saved is not None:  # "" means the user removed the shortcut
                keys = [k for k in str(saved).split("\t") if k]
                a.setShortcuts([QKeySequence(k) for k in keys])

    def set_action_keys(self, a, keys):
        a.setShortcuts([QKeySequence(k) for k in keys])
        if keys == list(a.property("defaults") or []):
            self.settings.remove("shortcuts/" + a.property("aid"))
        else:
            self.settings.setValue("shortcuts/" + a.property("aid"), "\t".join(keys))

    def reset_all_shortcuts(self):
        self.settings.remove("shortcuts")
        for a in self.key_actions:
            a.setShortcuts([QKeySequence(k) for k in (a.property("defaults") or [])])

    def open_settings(self):
        self._menu_open = True
        SettingsDialog(self).exec()
        self._menu_open = False
        self._update_tips()

    # ---------- helpers ----------
    def cmd(self, *args, osd=None):
        try:
            self.mpv.command(*args)
            if osd:
                self.mpv.show_text(osd)
        except Exception as e:  # mpv raises if e.g. no file is loaded
            self.status.setText(f"{args[0]}: {e}")

    def seek_rel(self, s):
        self.cmd("seek", str(s), "relative+exact")

    def seek_abs_pct(self, p):
        self.cmd("seek", str(p), "absolute-percent+exact")

    def change_volume(self, d):
        self.mpv.volume = max(0.0, min(200.0, (self.mpv.volume or 0) + d))
        self.mpv.show_text(f"Volume: {int(self.mpv.volume)}%")

    def toggle_pause(self):
        if self.mpv.idle_active:
            return self.open_dialog()
        self.mpv.pause = not self.mpv.pause

    def toggle_mute(self):
        self.mpv.mute = not self.mpv.mute
        self.mpv.show_text("Muted" if self.mpv.mute else "Unmuted")

    def stop(self):
        self.save_resume()
        self.cmd("stop")

    # ---------- settings helpers ----------
    def setting(self, key, default):
        v = self.settings.value(key, default)
        return v if not isinstance(v, str) else v.lower() in ("true", "1", "yes")

    def shots_dir(self):
        return Path(self.settings.value("general/shot_dir", str(SHOTS)))

    def apply_video_settings(self, *_, quiet=False):
        """Push the Video menu / Settings toggles to mpv and save them."""
        hq = self.hq.isChecked()
        self.mpv.scale = "ewa_lanczossharp" if hq else "bilinear"
        self.mpv.cscale = "ewa_lanczossharp" if hq else "bilinear"
        self.mpv.dscale = "mitchell" if hq else "bilinear"
        self.mpv.deband = self.deband.isChecked()
        self.mpv.interpolation = self.interp.isChecked()
        self.mpv.deinterlace = self.deint.isChecked()
        self.mpv.hwdec = "auto-safe" if self.hwdec_act.isChecked() else "no"
        self.mpv.sharpen = self.sharpen
        for key, a in (("hq", self.hq), ("deband", self.deband), ("interp", self.interp),
                       ("deint", self.deint), ("hwdec", self.hwdec_act)):
            self.settings.setValue("video/" + key, a.isChecked())
        self.settings.setValue("video/sharpen", self.sharpen)
        if not quiet:
            on = [n for n, a in (("HQ scaling", self.hq), ("Deband", self.deband),
                                 ("Smooth motion", self.interp), ("Deinterlace", self.deint),
                                 ("HW decode", self.hwdec_act)) if a.isChecked()]
            if self.sharpen:
                on.append(f"Sharpen {self.sharpen:.1f}")
            self.mpv.show_text("Video: " + (", ".join(on) or "basic"), 2000)

    SHARPEN_LEVELS = (0.0, 0.3, 0.6, 1.0)

    def cycle_sharpen(self):
        lv = self.SHARPEN_LEVELS
        i = min(range(len(lv)), key=lambda k: abs(lv[k] - self.sharpen))
        self.sharpen = lv[(i + 1) % len(lv)]
        self.apply_video_settings()

    def adjust(self, prop, d):
        v = max(-100, min(100, int(getattr(self.mpv, prop) or 0) + d))
        setattr(self.mpv, prop, v)
        self.mpv.show_text(f"{prop.capitalize()}: {v:+d}")

    def reset_all_video(self):
        self.reset_video()
        self.reset_picture()
        self.mpv.show_text("Video reset")

    # ---------- clear sound ----------
    def apply_fx(self, *_, quiet=False):
        on = [l for l, *_ in AUDIO_FX if self.fx_actions[l].isChecked()]
        chain = ",".join(f for l, _, _, f in AUDIO_FX if l in on)
        try:
            self.mpv.af = f"lavfi=[{chain}]" if chain else ""
        except Exception as e:
            self.status.setText(f"Audio filter error: {e}")
            return
        self.settings.setValue("audio_fx", on)
        if quiet:
            return
        names = {l: t.split(" (")[0] for l, t, *_ in AUDIO_FX}
        self.mpv.show_text("Sound: " + (", ".join(names[l] for l in on) if on else "original"), 2000)

    def clear_sound_preset(self):
        preset = ("denoise", "voice", "level", "limiter")
        already = all(self.fx_actions[l].isChecked() for l in preset)
        for l, a in self.fx_actions.items():
            a.setChecked(False if already else l in preset)
        self.apply_fx()

    def fx_all_off(self):
        for a in self.fx_actions.values():
            a.setChecked(False)
        self.apply_fx()

    def reset_video(self):
        for p, v in (("video_zoom", 0.0), ("video_pan_x", 0.0), ("video_pan_y", 0.0)):
            setattr(self.mpv, p, v)
        self.cmd("set", "video-rotate", "0")
        self.cmd("set", "video-aspect-override", "-1")

    def reset_picture(self):
        for p in ("brightness", "contrast", "saturation", "gamma", "hue"):
            self.cmd("set", p, "0")
        self.mpv.show_text("Picture reset")

    def save_resume(self):
        try:
            if not self.mpv.idle_active and self.setting("general/resume", True):
                self.mpv.command("write-watch-later-config")
        except Exception:
            pass

    # ---------- opening ----------
    def open_paths(self, paths, append=False):
        files = []
        for p in paths:
            p = str(p)
            if os.path.isdir(p):
                files += sorted(str(f) for f in Path(p).iterdir()
                                if f.suffix.lower().lstrip(".") in VIDEO_EXTS)
            else:
                files.append(p)
        if not files:
            return self.status.setText("No playable files found")
        self.save_resume()
        self.mpv.loadfile(files[0], "append-play" if append else "replace")
        for f in files[1:]:
            self.mpv.loadfile(f, "append")
        self.mpv.pause = False
        for f in files[:1]:
            self.add_recent(f)

    def open_dialog(self):
        flt = "Media files (" + " ".join(f"*.{e}" for e in VIDEO_EXTS) + ");;All files (*)"
        files, _ = QFileDialog.getOpenFileNames(self, "Open media", self.settings.value("lastdir", ""), flt)
        if files:
            self.settings.setValue("lastdir", os.path.dirname(files[0]))
            self.open_paths(files)

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Open folder", self.settings.value("lastdir", ""))
        if d:
            self.open_paths([d])

    def open_url(self):
        from PySide6.QtWidgets import QInputDialog
        url, ok = QInputDialog.getText(self, "Open URL", "Network stream URL (http, rtsp, rtmp, hls…):")
        if ok and url.strip():
            self.open_paths([url.strip()])

    def load_sub(self):
        flt = "Subtitles (" + " ".join(f"*.{e}" for e in SUB_EXTS) + ");;All files (*)"
        f, _ = QFileDialog.getOpenFileName(self, "Load subtitle", self.settings.value("lastdir", ""), flt)
        if f:
            self.cmd("sub-add", f, "select", osd="Subtitle loaded")

    def load_audio(self):
        f, _ = QFileDialog.getOpenFileName(self, "Load audio track", self.settings.value("lastdir", ""))
        if f:
            self.cmd("audio-add", f, "select", osd="Audio track loaded")

    def add_recent(self, f):
        rec = [x for x in self._recent_list() if x != f]
        self.settings.setValue("recent", ([f] + rec)[:15])
        self._fill_recent()
        self.welcome.set_recent(self._recent_list())

    def _recent_list(self):
        rec = self.settings.value("recent") or []
        return [rec] if isinstance(rec, str) else list(rec)

    def _fill_recent(self):
        self.recent_menu.clear()
        rec = self.settings.value("recent") or []
        if isinstance(rec, str):
            rec = [rec]
        for f in rec:
            self.recent_menu.addAction(os.path.basename(f) or f, lambda f=f: self.open_paths([f]))
        if not rec:
            self.recent_menu.addAction("(empty)").setEnabled(False)

    def goto_time(self):
        from PySide6.QtWidgets import QInputDialog
        t, ok = QInputDialog.getText(self, "Go to time", "Time (e.g. 1:23:45, 12:30 or 90):")
        if ok and t.strip():
            try:
                secs = sum(float(x) * 60 ** i for i, x in enumerate(reversed(t.strip().split(":"))))
                self.cmd("seek", str(secs), "absolute+exact")
            except ValueError:
                self.status.setText("Invalid time")

    def reveal(self, path):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # ---------- window state ----------
    def toggle_fullscreen(self):
        self.exit_fullscreen() if self.isFullScreen() else self.enter_fullscreen()

    def enter_fullscreen(self):
        self._dock_was_visible = self.dock.isVisible()
        self.dock.hide()
        self.menuBar().hide()
        self.showFullScreen()
        self.fs_btn.setIcon(ui.icon("unfullscreen"))
        self.on_mouse_activity()

    def exit_fullscreen(self):
        if not self.isFullScreen():
            return
        self.showNormal()
        self.menuBar().show()
        self.fs_btn.setIcon(ui.icon("fullscreen"))
        self.on_mouse_activity()
        if getattr(self, "_dock_was_visible", False):
            self.dock.show()

    def toggle_on_top(self):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.ontop.isChecked())
        self.show()

    def toggle_playlist(self):
        self.dock.setVisible(not self.dock.isVisible())

    def eventFilter(self, obj, ev):
        if (ev.type() == QEvent.MouseMove and hasattr(self, "hide_timer")
                and isinstance(obj, QWidget) and obj.window() is self):
            self.on_mouse_activity()
        return False

    def on_mouse_activity(self):
        self.video.unsetCursor()
        idle = self._idle()
        self.controls.setVisible(not idle)
        self.top_bar.setVisible(not idle)
        self.hide_timer.start()

    def _idle(self):
        try:
            return bool(self.mpv.idle_active)
        except Exception:
            return True

    def hide_overlay(self):
        """Fade controls away while a video plays and the mouse rests (keeps them while paused)."""
        try:
            paused = self.mpv.pause
        except Exception:
            paused = True
        if (paused or self._idle() or getattr(self, "_menu_open", False)
                or self.controls.underMouse() or self.top_bar.underMouse() or self._seeking):
            return
        self.controls.hide()
        self.top_bar.hide()
        self.video.setCursor(Qt.BlankCursor)

    # ---------- seek bar ----------
    def on_seek_move(self, v):
        dur = self.mpv.duration
        if dur:
            self.pos_label.setText(fmt_time(dur * v / 10000))
            self.cmd("seek", str(v / 100), "absolute-percent+keyframes")

    def on_seek_release(self):
        self.cmd("seek", str(self.seek.value() / 100), "absolute-percent+exact")
        self._seeking = False

    # ---------- periodic refresh ----------
    def refresh_ui(self):
        m = self.mpv
        try:
            pos, dur, idle = m.time_pos, m.duration, m.idle_active
        except Exception:
            return
        # start screen vs player
        if idle != getattr(self, "_was_idle", None):
            self._was_idle = idle
            self.welcome.setVisible(bool(idle))
            if idle:
                self.welcome.set_recent(self._recent_list())
            self.on_mouse_activity()
        if not self._seeking:
            self.pos_label.setText(fmt_time(pos) if pos is not None else "0:00")
            if dur and pos is not None:
                self.seek.blockSignals(True)
                self.seek.setValue(int(pos / dur * 10000))
                self.seek.blockSignals(False)
        if self._show_remaining and dur and pos is not None:
            self.dur_label.setText("-" + fmt_time(max(0, dur - pos)))
        else:
            self.dur_label.setText(fmt_time(dur) if dur else "0:00")
        playing = not (m.pause or idle)
        if playing != getattr(self, "_was_playing", None):
            self._was_playing = playing
            self.play_btn.setIcon(ui.icon("pause" if playing else "play"))
            if not playing:
                self.on_mouse_activity()
        vol = int(m.volume or 0)
        if self.vol.value() != vol:
            self.vol.blockSignals(True)
            self.vol.setValue(vol)
            self.vol.blockSignals(False)
            self.vol_label.setText(f"{vol}%")
        muted = bool(m.mute)
        if muted != getattr(self, "_was_muted", None):
            self._was_muted = muted
            self.mute_btn.setIcon(ui.icon("mute" if muted else "vol"))
        sp = m.speed or 1
        self.speed_btn.setText(f"{sp:.2f}".rstrip("0").rstrip(".") + "×")
        for btn, on in ((self.sound_btn, any(a.isChecked() for a in self.fx_actions.values())),
                        (self.quality_btn, self.deband.isChecked() or self.interp.isChecked() or self.sharpen > 0),
                        (self.list_btn, self.dock.isVisible())):
            if btn.property("active") != on:
                btn.setProperty("active", on)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        title = None if idle else m.media_title
        self.setWindowTitle(f"{title} — {APP}" if title else APP)
        self.title_label.setText(title or "")
        if not idle:
            w, h, codec = m.width, m.height, m.video_codec
            hw = m.hwdec_current not in (None, "no")
            self.status.setText("   ·   ".join(str(x) for x in (
                (f"{h}p" if h and h in (480, 576, 720, 1080, 1440, 2160) else f"{w}×{h}") if w else None,
                (codec or "").split(" ")[0] or None, "HW" if hw else None,
                "HQ" if self.hq.isChecked() else None) if x))
        pl = m.playlist or []
        sig = tuple((e.get("filename"), e.get("current", False)) for e in pl)
        if sig != self._plist_sig:
            self._plist_sig = sig
            self.plist.clear()
            for e in pl:
                name = e.get("title") or os.path.basename(e.get("filename", ""))
                self.plist.addItem(("▶  " if e.get("current") else "     ") + name)

    # ---------- events ----------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() or u.toString() for u in e.mimeData().urls()]
        subs = [p for p in paths if p.rsplit(".", 1)[-1].lower() in SUB_EXTS]
        media = [p for p in paths if p not in subs]
        if media:
            self.open_paths(media, append=bool(e.modifiers() & Qt.ShiftModifier))
        for s in subs:
            self.cmd("sub-add", s, "select", osd="Subtitle loaded")

    def show_shortcuts(self):
        rows = []
        for menu in self.menuBar().actions():
            if not menu.menu():
                continue
            rows.append(f"<tr><td colspan=2><h3>{menu.text().replace('&', '')}</h3></td></tr>")
            for a in self._walk(menu.menu()):
                keys = ", ".join(s.toString(QKeySequence.NativeText) for s in a.shortcuts())
                if keys:
                    rows.append(f"<tr><td style='padding-right:20px'><b>{keys}</b></td><td>{a.text()}</td></tr>")
        rows.append("<tr><td><b>Double-click</b></td><td>Fullscreen</td></tr>"
                    "<tr><td><b>Mouse wheel</b></td><td>Volume</td></tr>"
                    "<tr><td><b>Shift+Drop</b></td><td>Append to playlist</td></tr>")
        dlg = QDialog(self)
        dlg.setWindowTitle("Keyboard Shortcuts")
        dlg.resize(520, 640)
        tb = QTextBrowser(dlg)
        tb.setHtml("<table>" + "".join(rows) + "</table>")
        QVBoxLayout(dlg).addWidget(tb)
        dlg.exec()

    def _walk(self, menu):
        for a in menu.actions():
            if a.menu():
                yield from self._walk(a.menu())
            elif not a.isSeparator():
                yield a

    def closeEvent(self, e):
        self.settings.setValue("volume", int(self.mpv.volume or 100))
        self.save_resume()
        self.poll.stop()
        self.video.shutdown()
        self.mpv.terminate()
        super().closeEvent(e)


class SettingsDialog(QDialog):
    """Settings: General, Video Quality, Sound and Keyboard Shortcuts. Changes apply and save immediately."""

    def __init__(self, p):
        super().__init__(p)
        self.p = p
        self.setWindowTitle(f"{APP} Settings")
        self.resize(760, 620)
        tabs = QTabWidget()
        tabs.addTab(self._general(), "General")
        tabs.addTab(self._video(), "Video Quality")
        tabs.addTab(self._sound(), "Sound")
        tabs.addTab(self._keys(), "Keyboard Shortcuts")
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.accept)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(box)

    # bind a checkbox to a checkable menu action, then re-apply
    def _bind(self, form, label, action, apply, tip=""):
        cb = QCheckBox(label)
        cb.setToolTip(tip)
        cb.setChecked(action.isChecked())

        def changed(v):
            action.setChecked(v)
            apply()
        cb.toggled.connect(changed)
        form.addRow(cb)
        return cb

    def _general(self):
        w = QWidget()
        f = QFormLayout(w)
        resume = QCheckBox("Resume videos where I left off")
        resume.setChecked(self.p.setting("general/resume", True))

        def set_resume(v):
            self.p.settings.setValue("general/resume", v)
            self.p.mpv.save_position_on_quit = v
            self.p.mpv.resume_playback = v
        resume.toggled.connect(set_resume)
        f.addRow(resume)
        self._bind(f, "Hardware decoding (smoother playback, less battery)", self.p.hwdec_act,
                   lambda: self.p.apply_video_settings(quiet=True))

        row = QHBoxLayout()
        self.shot_label = QLabel(str(self.p.shots_dir()))
        self.shot_label.setWordWrap(True)
        btn = QPushButton("Change…")
        btn.clicked.connect(self._pick_shot_dir)
        row.addWidget(self.shot_label, 1)
        row.addWidget(btn)
        f.addRow("Screenshot folder:", row)
        fmt = QComboBox()
        fmt.addItems(["png", "jpg", "webp"])
        fmt.setCurrentText(str(self.p.settings.value("general/shot_format", "png")))

        def set_fmt(v):
            self.p.settings.setValue("general/shot_format", v)
            self.p.mpv.screenshot_format = v
        fmt.currentTextChanged.connect(set_fmt)
        f.addRow("Screenshot format:", fmt)
        f.addRow(QLabel("<i>Your video files are only ever read, never changed.</i>"))
        return w

    def _pick_shot_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Screenshot folder", str(self.p.shots_dir()))
        if d:
            self.p.settings.setValue("general/shot_dir", d)
            self.p.mpv.screenshot_directory = d
            self.shot_label.setText(d)

    def _video(self):
        w = QWidget()
        f = QFormLayout(w)
        ap = lambda: self.p.apply_video_settings(quiet=True)
        self._bind(f, "High-quality scaling (sharper picture when resized)", self.p.hq, ap)
        self._bind(f, "Deband (removes colour banding in skies and dark scenes)", self.p.deband, ap)
        self._bind(f, "Smooth motion (frame interpolation)", self.p.interp, ap)
        self._bind(f, "Deinterlace (for old TV / DVD recordings)", self.p.deint, ap)
        sh = QComboBox()
        names = ["Off", "Low", "Medium", "High"]
        sh.addItems(names)
        lv = self.p.SHARPEN_LEVELS
        sh.setCurrentIndex(min(range(len(lv)), key=lambda k: abs(lv[k] - self.p.sharpen)))

        def set_sharpen(i):
            self.p.sharpen = lv[i]
            ap()
        sh.currentIndexChanged.connect(set_sharpen)
        f.addRow("Sharpen:", sh)
        return w

    def _sound(self):
        w = QWidget()
        f = QFormLayout(w)
        f.addRow(QLabel("Live sound clean-up. It only changes what you hear, never the file."))
        self.fx_boxes = {}
        for label, text, *_ in AUDIO_FX:
            self.fx_boxes[label] = self._bind(f, text, self.p.fx_actions[label],
                                              lambda: self.p.apply_fx(quiet=True))
        row = QHBoxLayout()
        b1 = QPushButton("Clear Sound preset")
        b2 = QPushButton("All off (original sound)")

        def preset():
            self.p.clear_sound_preset()
            self._sync_fx()

        def off():
            self.p.fx_all_off()
            self._sync_fx()
        b1.clicked.connect(preset)
        b2.clicked.connect(off)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        f.addRow(row)
        return w

    def _sync_fx(self):
        for l, cb in self.fx_boxes.items():
            cb.blockSignals(True)
            cb.setChecked(self.p.fx_actions[l].isChecked())
            cb.blockSignals(False)

    # ---------- shortcuts editor ----------
    def _keys(self):
        w = QWidget()
        v = QVBoxLayout(w)
        info = QLabel("Click a shortcut and press the new key. Use × to remove it. "
                      + ("On Mac, ⌘ is Command, ⌥ Option, ⇧ Shift." if sys.platform == "darwin" else ""))
        info.setWordWrap(True)
        v.addWidget(info)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search actions…")
        self.search.textChanged.connect(self._filter)
        v.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Menu", "Action", "Shortcut", "Also"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(2, 170)
        self.table.setColumnWidth(3, 150)
        v.addWidget(self.table, 1)
        reset = QPushButton("Reset all shortcuts to defaults")
        reset.clicked.connect(self._reset_keys)
        v.addWidget(reset, 0, Qt.AlignLeft)
        self._fill_keys()
        return w

    def _fill_keys(self):
        self.table.setRowCount(0)
        self.editors = []
        for a in self.p.key_actions:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(a.property("menu")))
            self.table.setItem(r, 1, QTableWidgetItem(a.text()))
            sc = a.shortcuts()
            ed = QKeySequenceEdit(sc[0] if sc else QKeySequence())
            ed.setMaximumSequenceLength(1)
            ed.setClearButtonEnabled(True)
            ed.editingFinished.connect(lambda a=a, ed=ed: self._key_changed(a, ed))
            ed.keySequenceChanged.connect(
                lambda seq, a=a, ed=ed: seq.isEmpty() and self._key_changed(a, ed))
            self.table.setCellWidget(r, 2, ed)
            self.table.setItem(r, 3, QTableWidgetItem(
                ", ".join(s.toString(QKeySequence.NativeText) for s in sc[1:])))
            self.editors.append(ed)
        self._filter(self.search.text())

    def _key_changed(self, a, ed):
        new = ed.keySequence().toString(QKeySequence.PortableText)
        old = [s.toString(QKeySequence.PortableText) for s in a.shortcuts()]
        rest = old[1:]
        if new and old and new == old[0]:
            return
        if new:
            for other in self.p.key_actions:
                if other is not a and new in [s.toString(QKeySequence.PortableText) for s in other.shortcuts()]:
                    QMessageBox.warning(self, "Shortcut in use",
                                        f"“{ed.keySequence().toString(QKeySequence.NativeText)}” is already used by "
                                        f"“{other.text()}”.\nChange or remove that one first.")
                    ed.setKeySequence(QKeySequence(old[0]) if old else QKeySequence())
                    return
        keys = ([new] if new else []) + [k for k in rest if k != new]
        self.p.set_action_keys(a, keys)

    def _reset_keys(self):
        if QMessageBox.question(self, "Reset shortcuts", "Reset all shortcuts to their defaults?") == QMessageBox.Yes:
            self.p.reset_all_shortcuts()
            self._fill_keys()

    def _filter(self, text):
        t = text.lower()
        for r in range(self.table.rowCount()):
            hit = not t or t in self.table.item(r, 1).text().lower() or t in self.table.item(r, 0).text().lower()
            self.table.setRowHidden(r, not hit)


def self_test(app, video, shot=None):
    """Play `video` with every sound filter on. Exit code 0 means picture and sound both ran.
    Used to check packaged builds; it keeps its own settings and leaves the user's alone."""
    settings = QSettings(APP, "SelfTest")
    settings.clear()
    settings.setValue("general/resume", False)
    w = Player([video], settings)
    w.mpv.ao = "null"
    for a in w.fx_actions.values():
        a.setChecked(True)
    w.apply_fx(quiet=True)
    w.show()
    result = {"code": 1}

    def finish():
        timer.stop()
        settings.clear()
        w.close()
        app.exit(result["code"])

    def check():
        if (w.mpv.time_pos or 0) < 1 or (w.mpv.audio_pts or 0) < 1:
            return
        img = w.video.grabFramebuffer()
        colours = {img.pixel(img.width() * x // 12, img.height() * y // 12)
                   for x in range(1, 12) for y in range(3, 9)}
        if len(colours) < 4:  # still a blank frame
            return
        if shot:
            w.grab().save(shot)
        result["code"] = 0
        finish()

    timer = QTimer(w, interval=250, timeout=check)
    timer.start()
    QTimer.singleShot(30000, lambda: result["code"] and finish())
    return app.exec()


def main():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    ui.apply_theme(app)
    app.setWindowIcon(ui.app_icon())
    args = [a for a in sys.argv[1:] if not a.startswith("-psn")]
    if args[:1] == ["--self-test"]:
        sys.exit(self_test(app, *args[1:3]))
    w = Player(args)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
