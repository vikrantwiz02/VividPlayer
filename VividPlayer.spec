# PyInstaller build for macOS and Windows. Use build_mac.sh or build_windows.bat.
import platform
import re
import subprocess
import sys

version = re.search(r'__version__ = "(.+?)"', open("vividplayer.py", encoding="utf-8").read()).group(1)
mac = sys.platform == "darwin"
if mac:
    brew = subprocess.check_output(["brew", "--prefix"], text=True).strip()
    libs = [f"{brew}/lib/libmpv.2.dylib"]
else:
    libs = ["libmpv-2.dll", "vulkan-1.dll"]  # libmpv cannot load without vulkan-1.dll

a = Analysis(["vividplayer.py"], binaries=[(lib, ".") for lib in libs],
             datas=[("LICENSE", "."), ("THIRD_PARTY.md", ".")])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VividPlayer", console=False, upx=False,
          icon="assets/VividPlayer.icns" if mac else "assets/VividPlayer.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="VividPlayer", upx=False)
if mac:
    app = BUNDLE(coll, name="VividPlayer.app", icon="assets/VividPlayer.icns",
                 bundle_identifier="app.vividplayer", version=version,
                 # Homebrew's libraries need at least the macOS version they were installed on.
                 info_plist={"LSMinimumSystemVersion": platform.mac_ver()[0].split(".")[0] + ".0",
                             "LSApplicationCategoryType": "public.app-category.video"})
