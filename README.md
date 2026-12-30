<p align="center"><img src="assets/icon.png" width="128" alt="VividPlayer icon"></p>

<h1 align="center">VividPlayer</h1>

<p align="center">
  A video player for macOS and Windows that plays almost any file, with sharp picture and clear sound.
</p>

<p align="center">
  <a href="https://github.com/vikrantwiz02/VividPlayer/releases/latest"><strong>Download the latest release</strong></a>
  <br>
  macOS 15 or later (Apple Silicon) · Windows 10 and 11 (64-bit)
</p>

<p align="center"><img src="docs/player.jpg" width="820" alt="VividPlayer playing a video"></p>

## Features

- **Plays almost everything.** MP4, MKV, AVI, MOV, WebM, WMV, FLV, MPEG-TS, VOB and more, with H.264, HEVC, AV1, VP9 and ProRes. No codec packs. Network streams work too.
- **Better picture.** High-quality scaling, debanding, sharpening, smooth motion, deinterlacing and hardware decoding.
- **Clear Sound.** Live noise reduction, voice boost, volume leveller, bass, treble and a limiter that stops crackle. Press `E` for the preset. Volume goes up to 200%.
- **Subtitles and audio tracks.** Switch tracks, load external files, and adjust subtitle size, position and timing.
- **Precise control.** Frame stepping, A-B loop, chapters, speed control, zoom, rotation and screenshots.
- **Resumes** where you left off.
- **Your own shortcuts.** Every action can be changed in Settings.
- **Your files stay untouched.** Videos are opened read-only.

<p align="center">
  <img src="docs/start.png" width="49%" alt="Start screen">
  <img src="docs/settings.png" width="41%" alt="Keyboard shortcut settings">
</p>

## Install

### macOS

1. Download the `.dmg`, open it, and drag VividPlayer to Applications.
2. Open VividPlayer. macOS blocks it the first time, because the app is not notarized by Apple.
3. Go to **System Settings → Privacy & Security**, scroll down, and click **Open Anyway**.

### Windows

1. Download the `.zip` and extract the whole folder.
2. Run `VividPlayer.exe`. If SmartScreen appears, click **More info → Run anyway**, because the app is not code-signed.

## Main shortcuts

On a Mac, use `⌘` where the table says `Ctrl`. Press `H` in the app for the full list.

| Key | Action | Key | Action |
|---|---|---|---|
| `Space` or `K` | Play / pause | `F` or double-click | Fullscreen |
| `←` / `→` | Seek 5 seconds | `J` / `L` | Seek 10 seconds |
| `↑` / `↓` or wheel | Volume | `M` | Mute |
| `,` / `.` | Previous / next frame | `[` / `]` | Slower / faster |
| `E` | Clear Sound preset | `A` | Next audio track |
| `C` / `V` | Next subtitle / show or hide | `Z` / `X` | Subtitle timing |
| `N` / `B` | Next / previous file | `P` | Playlist |
| `S` | Screenshot | `I` | Media info |
| `Ctrl+O` | Open files | `Ctrl+,` | Settings |

## Build it yourself

You need Python 3.10 to 3.13.

**macOS**

```bash
brew install mpv
./build_mac.sh        # creates dist/VividPlayer.app
./run.sh video.mkv    # or run from source, after building once
```

**Windows:** put `libmpv-2.dll` from an [mpv-dev x86_64 build](https://github.com/shinchiro/mpv-winbuild-cmake/releases) and `vulkan-1.dll` (from `C:\Windows\System32` or the [Vulkan Runtime](https://vulkan.lunarg.com/sdk/home#windows)) in this folder, then run `build_windows.bat`.

## Licence

[GPL-3.0-or-later](LICENSE). VividPlayer is built on [mpv](https://mpv.io), [FFmpeg](https://ffmpeg.org) and [Qt](https://www.qt.io). See [THIRD_PARTY.md](THIRD_PARTY.md).
