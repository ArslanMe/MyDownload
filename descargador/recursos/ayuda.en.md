# Descargador help

## Getting started

Descargador downloads **videos** (from YouTube and more than 1800 websites) and **any file** with a direct link: programs (`.exe`, `.msi`), documents (`.pdf`), archives (`.zip`, `.rar`), images…

1. Copy the link in your browser.
2. Paste it in the field at the top of the **Downloads** tab.
3. Choose the **quality** in the drop-down list (it only affects videos).
4. Press **Download** (or Enter).

The download appears in the list with its progress. When it finishes, **double-click** it to open the file.

By default everything is saved in `Downloads\Descargador`. To change it: **File → Change folder…**.

## Installer or portable

Descargador is published in two ways; choose the one you prefer (both are the same program):

- **Installer** (`Descargador-instalador.exe`): installs it, without asking for administrator rights, in `%LOCALAPPDATA%\Programs\Descargador`. It creates a shortcut in the **Start menu** and, if you want, on the **desktop**. It is uninstalled like any program, from **Settings → Apps → Installed apps**. If you prefer it for all users of the PC, the wizard lets you choose that; then it does ask for permission.
- **Portable** (`Descargador-windows.zip`): extract it wherever you want (even on a USB stick) and open `Descargador.exe`. It creates no shortcuts and does not appear in Installed apps. To remove it, delete the folder.

Each one **updates in its own way**: the installed one runs the new installer silently; the portable one copies the new files over the old ones. Your settings and your download list are never lost, because they are stored separately (see *Where it stores its data*). They are not deleted when uninstalling either, in case you install it again.

### Start with Windows

With **Options → Appearance → Start with Windows** (or the installer checkbox), Descargador opens by itself when you sign in to Windows, **hidden in the tray**: ready for the scheduler and pending downloads, with no windows in the way. It works the same in the installed and the portable version. If you move the portable folder, it fixes itself the next time you open it.

### Only one copy open

If Descargador is already open (for example, hidden in the tray) and you open it again from the Start menu, no second copy opens: the window of the one already running appears. Two copies at once would overwrite each other's download list.

### Language

**Options → Appearance → Language**: Spanish, English, or **Automatic** (Spanish if Windows is in Spanish, English otherwise). The change applies the next time you open the program.

## Downloading videos

Paste the link of a video from YouTube, Vimeo, TikTok, X, Instagram, Twitch… and the program downloads it with **yt-dlp**.

**Quality** (drop-down list next to the Download button):

- **Best quality**: the highest available (it can be 4K).
- **Video 1080p / 720p / 480p / 360p**: at most that resolution, in MP4.
- **Audio only (MP3)**: just the sound, converted to MP3.

**Formats…**: if you want a specific format, paste the link and press **Formats…**. You will see the full list (resolution, codec, size) and can choose one. *Video only* formats have no sound: the program adds the best audio automatically.

If the link is a video inside a playlist (`watch?v=…&list=…`), the program asks whether you want **only this video** or **the whole playlist**.

## Playlists and channels

Paste the link of a YouTube playlist. The program reads the index (without downloading anything yet), tells you how many videos it has and, if you accept, adds **each video as its own download**, in a subfolder named after the playlist.

Private or deleted videos in the playlist are skipped automatically.

**Channels:** paste the link of a channel (`youtube.com/@name`) in the **Link grabber** and you will see **one package per section**: **Videos**, **Shorts**, **Live** and **Playlists** (the ones the channel has). Check what you want:

- Videos go to `Channel\Videos`, `Channel\Shorts`…
- Each **playlist** is one row: when added, its videos are read and go to `Channel\Playlist name`.

If you paste a specific tab (`youtube.com/@name/videos`), it is treated as a normal playlist.

## Subtitles, cover art and cookies

In **Tools → Options → Videos**:

- **Use the session from**: the program uses your browser's session (its *cookies*) to download age-restricted videos, private videos you have access to, or members-only videos. It also makes YouTube ask "confirm you're not a bot" less often. It works best with **Firefox**: **Chrome and Edge**, on Windows, encrypt their cookies in a way that yt-dlp often **cannot read**. If they cannot be read, the program continues **without your session** (instead of failing) and shows a ⚠ on the download.
- **Imported cookies → Import cookies…**: the alternative when the program cannot read the browser's cookies (like JDownloader does). Install the **Cookie-Editor** extension in your browser, open YouTube (or whichever website) **while signed in**, click the Cookie-Editor icon → **Export** → *Netscape* or *JSON* (it is copied to the clipboard: paste it into a `.txt` file and save it) and import it here. From then on yt-dlp uses that session for every video. The program keeps its own copy in your user folder (you can delete the exported file); **it is like being signed in, do not share it**. **Remove** deletes it. If YouTube asks for your age again one day, export and import again (sessions expire).
- If a video asks to **confirm your age** or **that you're not a bot** and there is no session, the link grabber marks it as *Not checked* and the download fails with an error that **explains what to do**: import your cookies or grab the link with the extension.
- **Download subtitles**: in the languages you type (for example `es,en`). If a video has no real subtitles, the automatic ones are used. If YouTube does not allow downloading the subtitles (it happens often with translated automatic ones: "error 429"), **the video is downloaded anyway without them** and the status shows a ⚠: hover over it to see why.
- **Embed them in the video**: they go inside the MP4 as a track you turn on in the player. If you uncheck it, they are saved as an `.srt` file next to the video.
- **Use the thumbnail as cover art**: the video image becomes the cover (also in MP3s), and the title and author are saved inside the file.

## Downloading files

Paste the direct link of a file (for example `https://web.com/program.exe`). The program:

- Uses the **name given by the server** (even if the link is something like `download.php?id=7`).
- **Never overwrites** a file you already have: if it exists, it adds ` (1)`.
- Downloads the file **in pieces through several connections at once** if the server allows it, which is usually much faster.

If you paste the link of a **web page** (not a file):

- If it is a **download page** (for example, the page of a **MediaFire** file, with its *Download* button), the program finds the button and downloads **the file it points to**. There is no need to look for the "more direct" link.
- Otherwise, it looks for a video in it. To see all the files it contains, use the **Link grabber**.

Some websites are protected by **Cloudflare** and sometimes ask to verify in the browser that you are human; a program cannot pass that check. Descargador then tells you: open it in the browser (right-click the row → **Open in browser**, also in the grabber) and use the **extension** (right-click the download button → *Download link with Descargador*; or, with the extension's *Send the browser's downloads to Descargador* checkbox, just click the download button).

## Link grabber

The **Link grabber** tab lets you see **everything that can be downloaded** on a page before choosing.

1. Paste the link of a page and press **Analyze**.
2. A **package** appears with its files and videos: type, size, server and whether it is **online** (checked without downloading them). **Offline** only means the file or video is not there (deleted, private…). If it could not be checked (for example, YouTube asks "confirm you're not a bot"), it says **Not checked** and stays checked: hover over it to see why.
3. Check what you want (the package checkbox checks or unchecks everything).
4. Press **Add checked to downloads**.
5. In the **Downloads** tab they appear as **Not started** (and selected). If you want, change the quality of each video: right-click → **Quality** (or **Specific formats…** for one). Then press **Start** on the toolbar (with nothing selected, it starts all the ones not started).

If you prefer them to start right away, check **Start downloading right away**, next to the add button.

**Views panel** (on the right): checkboxes by **file type**, **server** and **availability**, with their count. What you uncheck is hidden and **is not added** to downloads.

**Watch clipboard**: with this checkbox on, every time you copy (Ctrl+C) a video or file link in any program, it appears in the grabber by itself. Normal pages (a news article, a search engine…) are not grabbed automatically.

You can paste **several links at once** (a text with many links): they are grouped into a single package.

With the right mouse button: check or uncheck the selection, **copy links** (Ctrl+C) and **remove** (Del).

### Special links the grabber understands

- **Archives split into volumes** (`movie.part1.rar`, `movie.part2.rar`…, `data.7z.001`, `.002`…, `old.rar` + `old.r00`…, `backup.zip` + `backup.z01`…): each group goes to **its own package** ("movie (3 parts)"), so you can check or uncheck them all at once. All parts are needed to extract.
- **Already in your list**: if a link is already in the download list, it appears **in italics and unchecked**, so you do not download it twice. You can still check it if you want.
- **Server folders** (the "Index of /…" pages): their **subfolders** are read too (up to 3 levels) and when downloading **the same folder tree** is created inside a folder named after the server's folder.
- **GitHub Releases** (`github.com/user/project/releases/tag/v1.0` or `…/releases/latest`): all their files appear with their **size** and their **SHA-256 checksum**, which is verified automatically when the download finishes.

## Extract when finished

When an **archive** (`.zip`, `.rar`, `.7z`, `.tar`, `.tar.gz`…) finishes downloading, Descargador extracts it automatically, like JDownloader. It uses **7-Zip**, which is included.

- **Archives split into parts** (`movie.part1.rar`, `movie.part2.rar`…, `data.7z.001`, `.002`…, `old.rar` + `old.r00`…, `backup.zip` + `backup.z01`…): it waits until **all** of them are downloaded. Meanwhile, the status says **"waiting for the other parts"**.
- **Where:** by default, in a **folder named after the archive** (`movie.part1.rar` → folder `movie`). If there is only one thing inside (a video, or a folder), it leaves it as it is, without repeated folders. It never overwrites anything: if it already exists, it adds "(1)".
- **Status:** *Extracting… 45%*, and when done **"Completed · extracted"**. If it fails, **"extraction error"**; hover the mouse over it to see why (wrong password, missing parts, damaged archive…).
- **Manually:** right-click → **Extract** (also when the automatic option is off, or to do it again).
- **Passwords:** in **Options → Extract** you can write your usual passwords, one per line. They are tried automatically, one by one. They are stored unencrypted on this computer.
- **If it is password-protected and none in your list works**, the program **asks you** for it (if you are looking at the window; if it is in the tray, it notifies you and the status says "password needed": press **Extract** to type it). If it is correct and you leave the checkbox checked, **it is saved** in your list for next time.
- **Delete the archives** when everything went well: optional (off by default). If they are deleted, *Open file* opens what was extracted. If one **cannot be deleted** (for example, because it is open in another program or the antivirus is scanning it), you are notified and the row shows a ⚠ with the file and the reason: so you know it is still there.
- **Extract at once**: by default, **one at a time** (the rest wait their turn: "waiting to extract"). It is fastest on a normal disk and does not slow down downloads; on a fast SSD you can raise it.

All of this can be changed in **Options → Extract**.

## Checksums (SHA-256)

A **checksum** (or *hash*) is a code calculated from the file's contents: if a single byte changes, the checksum is completely different. Many websites publish the checksum of their files so you can check that what you downloaded is **exactly** what they published (neither damaged on the way nor replaced by something else).

- **Automatic**: when the checksum is known (e.g. in a GitHub Release), the program verifies it when the download finishes. If it matches, the status is **Completed ✓**. If it does not match, the download stays in **Error** ("The checksum does not match") and is not retried automatically: do not open that file.
- **Manual**: right-click a completed download → **Verify checksum (SHA-256)…** (also in the Downloads menu). The file's checksum is calculated; paste the one published by the website and you will see **✓ Match** in green or **✗ NO match** in red. When you paste it, the algorithm is chosen automatically by its length (**MD5**, **SHA-1**, **SHA-256** or **SHA-512**). **Copy** takes the calculated checksum.

## Browser extension

With the extension, your browser (Chrome, Edge, Brave, Opera or Firefox) sends links to Descargador without copying and pasting.

**Installing it:** menu **Help → Browser extension…**, button **Prepare the folder**, and follow the steps in that window. In Chrome and Edge it is loaded with **Developer mode → Load unpacked**. In Firefox, for now, only as a temporary add-on (it is removed when Firefox closes).

**Using it:**

- **Right-click a link → Download link with Descargador.** It goes straight to the queue.
- **Right-click a video, audio or image → Download with Descargador.** If the video is one the website builds from pieces (YouTube and almost all of them), the page is sent and yt-dlp gets the video.
- **Right-click the page → Grab the links on this page.** They appear in the **Link grabber**, with what you see (including pages where you are logged in).
- **Select part of the page → Grab the selected links.** Only those in that part, including links written as text.
- **Descargador icon** on the toolbar: tells you whether the program is open, **downloads the page** (for videos) or **grabs its links**.
- **Send the browser's downloads to Descargador** (checkbox in the icon, off by default): when the browser starts downloading something, it is cancelled there and Descargador downloads it, like IDM does. If the program is closed, the browser downloads it as usual.

**Logged-in sessions:** the extension also sends the page you came from (*Referer*) and your **cookies for that website**, so files that require being logged in can be downloaded. Cookies are only sent to the link's server (never to another one it redirects to) and **are not saved**: they are forgotten when the download finishes or when the program closes. When you **grab the links of a page**, each link goes with your cookies for its website: so the link grabber checks and downloads, for example, an **age-restricted** YouTube video with your session. (On a YouTube page the navigation links —home, subscriptions, channels— are dropped: only videos and playlists are kept.)

**If the program is closed**, the extension opens it (the browser asks *Open Descargador?*; you can choose to always allow it) and sends the links when it is ready.

**Security:** the program only listens inside your PC (`127.0.0.1:9614`) and rejects anything coming from web pages, so no website can sneak downloads in. It can be turned off in **Options → Downloads → Receive links from the browser extension**.

## The download list

**Columns**: Name, Size, Progress, Speed, Time left, Status, Format and the date it was added. **Click a column title** to sort by it; click again to reverse the order.

**Categories** (on the left): All, Unfinished, Finished, Video, Music, Documents, Programs, Archives, Images and Other, each with its count.

**Double-click** a download:

- Finished: **opens the file**.
- Unfinished: opens its **progress window**.

**Right-click** (and the **Downloads** menu): View progress, Open file, Open containing folder, Copy link, Retry, Cancel and Remove from list (**Del** key). You can select several with **Ctrl** or **Shift**.

**Remove from list** does not delete files already downloaded; it does delete anything half-downloaded.

The list **is saved when closing**: whatever was pending appears as **Stopped** next time.

## Progress window

Double-click an unfinished download (or right-click → **View progress**). You will see:

- Size, how much it has downloaded, speed and time left.
- **Resumable**: whether the download can continue where it left off if it is interrupted.
- **The pieces each connection downloads**: a bar with the whole file, where each piece fills up, and a table with the details of each one.

Closing this window does **not** stop the download. To stop it, use **Cancel download**.

## Queue, connections and speed

On the toolbar:

- **At once**: how many downloads run at the same time (the rest wait **Queued**).
- **Connections**: how many connections each file uses (from 1 to 16). More connections are usually faster, but some servers do not allow it; the program adapts automatically. Many download sites only accept **a few connections at a time from your PC**: as soon as the server rejects one, the program learns how many it accepts and **shares that quota among all downloads from that server** (the extra connections wait their turn instead of insisting). That is why, with those sites, downloading several files at once is not faster than one at a time: the limit is the server's.
- **Pause queue**: stops everything that is running (without losing what was downloaded) and starts nothing else until you press it again.
- **Limit speed**: slows down all downloads together, so you can keep browsing or be on video calls while downloading. The speed is chosen in **Options → Downloads**.

## Resuming and retries

- **Cancelling** a download does **not** lose what was downloaded: with **Retry**, it continues where it left off. The same happens if the internet goes down or if you close the program halfway.
- Before continuing, the program checks that the file on the server has not changed. If it changed, it starts over (it never mixes two versions).
- **Automatic retries**: if a download fails because of a dropped connection or a server error, it is retried automatically after a countdown ("Retry 1/3 in 25 s"). Errors that do not fix themselves (link that does not exist, private video…) are not retried. It is set in **Options → Downloads**.

## Scheduler

**Downloads → Scheduler…** lets you download at a given time (for example, at night):

- **Start at** a time, on the **days** you check.
- **Stop at** another time (optional).
- When starting, it can **also retry** stopped or failed downloads.
- **When finished**: do nothing, close the program, **sleep**, **hibernate** or **shut down** the computer.

You can also choose what to do **when the current downloads finish, this time only**, without scheduling anything.

Before shutting down or sleeping, a **60-second countdown** appears with a **Cancel** button (Enter also cancels).

The program must be open at that time (it can be in the tray). It does not wake the computer if it is asleep.

## System tray and notifications

Descargador puts an icon in the **tray** (next to the Windows clock):

- **Closing the window hides it**; downloads continue. A click on the icon opens it again.
- To **really exit**: **Exit** in the icon's menu, or **File → Exit**.
- Hovering over the icon shows how many downloads are running and at what speed.
- When a download **finishes or fails** and you are not looking at the window, a Windows notification appears.

All of this can be turned off in **Options → Appearance**.

## Appearance: dark mode

In **Options → Appearance → Theme**:

- **Automatic**: follows Windows (if you switch Windows to dark with the program open, it changes immediately).
- **Light** or **Dark**: fixed.

## Updates

- **yt-dlp** (the video engine) updates itself: the program looks for a new version **on startup and every 6 hours**. When it downloads one, **"⟳ Restart to use yt-dlp X"** appears at the bottom in the status bar (and a notification): click it and the program closes and opens again with the new version. Keeping it up to date is important: **when YouTube changes something, videos stop being detected until yt-dlp publishes a fix** (it usually takes a day or two), and this way you get it as soon as it is out. **Deno** and **FFmpeg** are updated with each new version of the program itself.
- **The program itself**: if there is a new version, **"⬆ Version X available"** appears at the bottom, in the status bar. Clicking it shows what's new and the **Update now** button: the program downloads the new version (the installer if you installed it, the `.zip` if it is portable), checks that it arrived correctly, closes, updates and opens again. If you installed it, you will see the **installer's progress window**: wait until it finishes (do not open the program in the meantime; if you do, it will tell you it is being installed). When it opens it says **"Updated to version X"**; if something failed, it tells you why and where the log is.
- **Help → Check for updates now…** checks right away for the program **and yt-dlp**.
- **Help → Check for updates on startup** turns the automatic check on startup on or off.

## Keyboard shortcuts

| Shortcut | What it does |
|---|---|
| **F1** | Opens this help |
| **Enter** (in the link field) | Download / Analyze |
| **Del** (in the list) | Remove the selected downloads |
| **Ctrl+A** (in the list) | Select all |
| **Ctrl+C** (in the grabber) | Copy the selected links |
| **Alt+F**, **Alt+D**, **Alt+T**, **Alt+H** | Open the File, Downloads, Tools and Help menus |

## Common problems

**"Sign in to confirm you're not a bot" (YouTube)**: YouTube distrusts some downloads. Turn on **Options → Videos → Use the session from** with the browser where you have YouTube open (Firefox is best).

**Error 403 or "Video unavailable"**: the video may be private, age-restricted or blocked in your country. Try with the browser session. If it is a general YouTube error, it is usually fixed by a new version of yt-dlp, which the program installs automatically on startup.

**Windows says "Windows protected your PC" when opening the program**: it is because the program is not digitally signed. Click **More info → Run anyway**.

**The antivirus warns you**: it is common with programs made with PyInstaller that are not signed. You can make sure your copy is the official one by downloading it only from the project's *Releases* page on GitHub.

**A download stays in "Error"**: hover the mouse over the word **Error** to see why, and try **Retry**.

**A link's file does not appear in the grabber**: some pages create their links with JavaScript and they are not visible in their code; and links without an extension (`download.php?id=7`) are not listed. Paste that link directly in the Downloads tab.

## Where it stores its data

| What | Where |
|---|---|
| What you download | The chosen folder (by default `Downloads\Descargador`) |
| Settings | Windows registry: `HKEY_CURRENT_USER\Software\Descargador` |
| Download list | `%LOCALAPPDATA%\Descargador\descargas.json` |
| New versions of yt-dlp | `%LOCALAPPDATA%\Descargador\yt-dlp\` |
| Log of warnings and errors | `%LOCALAPPDATA%\Descargador\registro.txt` |
| The installed program | `%LOCALAPPDATA%\Programs\Descargador` (or `Program Files\Descargador` if it was installed for all users) |

To open `%LOCALAPPDATA%`, paste it into the File Explorer address bar.
