"""Renders the app icon to assets/ (PNG, macOS .icns, Windows .ico)."""
import os, subprocess, sys
from PySide6.QtGui import QGuiApplication
from PySide6.QtCore import Qt
app = QGuiApplication(sys.argv)
import ui
os.makedirs("assets", exist_ok=True)
img = ui.draw_app_icon(1024)
img.save("assets/icon.png")
img.scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation).save("assets/VividPlayer.ico")
if sys.platform == "darwin":
    d = "assets/VividPlayer.iconset"
    os.makedirs(d, exist_ok=True)
    for sz in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = sz * scale
            img.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(
                f"{d}/icon_{sz}x{sz}{'@2x' if scale == 2 else ''}.png")
    subprocess.run(["iconutil", "-c", "icns", d, "-o", "assets/VividPlayer.icns"], check=True)
print("icons written to assets/")
