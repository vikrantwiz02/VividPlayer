@echo off
REM Builds dist\VividPlayer\VividPlayer.exe
REM 1) Install Python 3.12 (python.org).  2) Download libmpv for Windows
REM    (mpv-dev-x86_64-*.7z from https://github.com/shinchiro/mpv-winbuild-cmake/releases)
REM    and put libmpv-2.dll next to this file.
REM 3) Put vulkan-1.dll next to this file too. Copy it from C:\Windows\System32, or take the
REM    x64 one from the Vulkan Runtime zip at https://vulkan.lunarg.com/sdk/home#windows
cd /d %~dp0
if not exist libmpv-2.dll (echo Put libmpv-2.dll in this folder first & exit /b 1)
if not exist vulkan-1.dll (echo Put vulkan-1.dll in this folder first & exit /b 1)
if not exist .venv (py -3.12 -m venv .venv && .venv\Scripts\pip install -r requirements.txt pyinstaller==6.22.3)
.venv\Scripts\pyinstaller --noconfirm VividPlayer.spec || exit /b 1
echo Built: dist\VividPlayer\VividPlayer.exe
