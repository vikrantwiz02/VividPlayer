# Third-party software

The downloadable VividPlayer apps include these projects, under their own licences:

| Project | Licence | Source |
|---|---|---|
| mpv / libmpv | GPL-2.0-or-later and LGPL-2.1-or-later | https://github.com/mpv-player/mpv |
| FFmpeg (built with x264 and x265) | GPL-3.0-or-later | https://ffmpeg.org |
| Qt and PySide6 | LGPL-3.0 | https://code.qt.io |
| Vulkan Loader (Windows app) | Apache-2.0 | https://github.com/KhronosGroup/Vulkan-Loader |
| python-mpv | GPL-2.0-or-later or LGPL-2.1-or-later | https://github.com/jaseg/python-mpv |
| Python | PSF-2.0 | https://www.python.org |
| PyInstaller bootloader | GPL-2.0 with an exception for bundled apps | https://github.com/pyinstaller/pyinstaller |

libmpv and FFmpeg use more libraries, such as libass, libplacebo, dav1d and HarfBuzz.

- **macOS:** the libraries are unmodified [Homebrew](https://github.com/Homebrew/homebrew-core) builds. Each formula there links to the exact source and build steps.
- **Windows:** libmpv is an unmodified build from [mpv-winbuild-cmake](https://github.com/shinchiro/mpv-winbuild-cmake), which holds its build scripts and source links.
