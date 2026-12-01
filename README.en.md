# MyDownload — Descargador

*[Versión en español](README.md)*

A download manager for **Windows**, in the style of IDM or JDownloader, written in Python with a PySide6 interface. The program is available in **Spanish and English** (*Options → Appearance → Language*; "Automatic" follows Windows).

Paste a link and the program decides how to download it:

| Link | What it does |
|---|---|
| A video from YouTube, Vimeo, TikTok, X… (the [1800+ sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) supported by yt-dlp) | Downloads it with **yt-dlp** in the chosen quality |
| A YouTube playlist or channel | Adds **each video** to the queue, in a subfolder named after the playlist |
| A direct link to a file (`.exe`, `.pdf`, `.zip`, images…) | Downloads it with the program's **own HTTP downloader** (several connections, resumable) |
| Any other web page | Looks for an embedded video; the **Link grabber** tab lists all its files |

## Main features

- **Multiple connections and resuming**: files are downloaded in pieces through several connections and continue where they left off after a cut, a cancel or a restart.
- **Link grabber** like JDownloader: see everything on a page (type, size, server, online/offline) before choosing; split archives grouped, "Index of /" folders, GitHub Releases with SHA-256.
- **Extract when finished** (7-Zip included): `.zip`, `.rar`, `.7z`, `.tar`… and split archives once all parts are downloaded, trying your saved passwords.
- **SHA-256 checksums**: verified automatically when known, or by hand with *Verify checksum…*.
- **Browser extension** (Chrome, Edge, Brave, Opera, Firefox): right-click to download or grab links, and optionally take over the browser's downloads.
- **Queue, speed limiter, scheduler** (start at a time, then sleep or shut down), **tray icon**, **dark mode**.
- **Automatic updates** of yt-dlp and of the program itself.

## Download

From the **Releases** page:

- **`Descargador-instalador.exe`** — the installer (no administrator rights needed; Start menu shortcut, optional "Start with Windows").
- **`Descargador-windows.zip`** — the portable version: extract it anywhere and open `Descargador.exe`.

Both include Python, FFmpeg, Deno and 7-Zip. Windows SmartScreen may warn that the program is not recognized (it is not digitally signed): click **More info → Run anyway**.

## From source

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Tests: `pip install -r requirements-dev.txt` and `python -m pytest`. To build the `.exe`, the `.zip` and the installer: `.\empaquetar\construir.ps1` (the installer needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)).

The source code and its comments are in Spanish: the project is also a way to learn how a program like this is built, step by step. The full documentation (in Spanish) is in [README.md](README.md); the in-app help is available in both languages.

## License

MIT © Raudel Camacho. The `.exe` includes FFmpeg (GPL), Deno (MIT), 7-Zip (LGPL + unRAR restriction), yt-dlp (Unlicense) and PySide6/Qt (LGPL).
