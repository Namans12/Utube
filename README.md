# UTube

UTube is a Windows desktop downloader for public YouTube videos, Shorts, finished replays and saved playlists. Paste multiple links, set a quality limit for the batch, then choose individual audio and video tracks where you need more control.

## Run the portable app

**[Download UTube.exe for Windows x64](https://github.com/Namans12/Utube/releases/latest/download/UTube.exe)** and double-click it. No separate Python, FFmpeg or Node.js installation is required. The unsigned application extracts its runtime to a temporary directory at startup. Queue state and settings stay in the current Windows profile when you copy the EXE to another PC.

For updates, close UTube and replace the EXE with the new release. [Release files](https://github.com/Namans12/Utube/releases/latest) include checksums, third-party notices and the corresponding [FFmpeg](https://ffmpeg.org/) source under LGPL 2.1 or later. See [build instructions](packaging/README.md) to reproduce the package.

## Run from source

1. Install Python 3.14 with Tk and the Windows Python launcher, FFmpeg with ffprobe, and Node.js 22 or newer. Make sure `py -3.14`, `ffmpeg`, `ffprobe` and `node` work in a new terminal.
2. Clone or unzip this repository into a writable directory.
3. Double-click **setup.cmd** to create a local Python environment and install yt-dlp with its default extras. The installer allows pre-release builds to pick up YouTube compatibility fixes.
4. Double-click **Launch.cmd**. The app uses one queue per Windows user. Close the app before updating.

If YouTube changes its player and format detection stops working, close UTube, rerun **setup.cmd** and open it again. Setup updates the downloader dependencies. Use Git or a new source archive to update the application itself.

## Manage the queue

1. Paste links into the box at the top. Separate links with spaces, commas or line breaks. A playlist page imports the playlist. A watch link with a playlist ID adds just the current video unless **Include the full playlist with video links** is checked.
2. Choose a quality and click **Add to queue**. A video ID appears only once, including across playlists. Remove its row to add another version. **Stop import** keeps entries already added.
3. Use Ctrl or Shift to select rows. **Apply to selected** assigns the quality menu choice. **Save to…** changes the folder for new items and selected waiting items. Double-click one waiting row or use **Formats…** for the detailed picker. Click **Save to queue** to pin the selected tracks.
4. Reorder rows with **Move up** and **Move down**, then click **Start queue**. One video runs at a time, with up to eight concurrent chunk requests within a track. The progress display shows the current track, speed and estimated time remaining for that track.
5. **Pause** holds selected items. **Pause queue** stops the whole queue after current requests settle. Click **Start queue** to continue a queue-wide pause. For individually paused, interrupted or failed items, select **Resume / retry**, then start the queue if idle.
6. **Remove** and **Clear done** only remove queue entries. Existing files are preserved. Select a row and click **Open folder** to see its destination. **Single video** opens the standalone picker and its partial-download recovery view.

## Quality and file size

- **Up to 1080p** is the default. Limits use the shorter image dimension so vertical Shorts work as expected. If the requested resolution is missing, the app selects the highest available resolution below the limit. It reports an error if there is no compatible option within the limit.
- **Best available** chooses by resolution, then frame rate. The app prefers direct transfers, then H.264 for compatibility at otherwise equal settings. **Audio only** selects a separate audio track.
- For exact choices, sort the video and audio tables by clicking their column headings. **Separate** means the video needs an audio track. Combined formats include their own sound. **Video only** removes audio. Some sources provide incomplete language or bitrate metadata.
- The app resolves presets when each video reaches the front of the queue. **Formats…** lets you check an estimate in advance. A tilde marks an estimate. HLS sizes can vary substantially. Allow about twice the selected size while temporary tracks and the final file coexist.
- FFmpeg copies streams without re-encoding. H.264 or AV1 with AAC produces MP4. VP9 with Opus produces WebM. Other combinations may require MKV. File names include the video ID and format IDs.

## Recovery and privacy

Queue state is saved atomically under `%LOCALAPPDATA%\Utube\queue.json`. It contains video links, titles, selected formats, paths and status. Temporary signed stream URLs are resolved again at download time. A damaged queue is left in place. Make a backup before moving the file aside to start a new queue.

Incomplete tracks and their selection information live in `.yt-part-*` folders in the destination. Use the same folder and tracks to resume. Direct transfers compare the last saved bytes against the source. If the source changed, select fresh formats or a new folder. Changing the tracks or destination can leave old partial files. Remove unwanted partial folders only after closing the app and confirming you no longer need those downloads.

UTube retries transient errors and refreshes expired links once on HTTP 403 or 410. If an exact track changes, select it again. A failed video remains visible while later jobs continue. Rate limits and insufficient disk space can stop the queue. Check the selected row for details before retrying. Completed outputs are checked for tracks, resolution and duration with ffprobe. The app refuses to replace an existing output.

Only public, accessible content is supported. Use the downloader for material you have permission to save. Live broadcasts, automatic mixes, sign-in flows and DRM are unsupported. A playlist can omit unavailable entries. YouTube availability, throttling and transfer speeds vary.

## Run tests

From the project directory in PowerShell, run `.\.venv\Scripts\python.exe -m unittest -v`. The tests use mocked metadata and a local HTTP server with generated media. They require Windows, Tk, FFmpeg and ffprobe. No YouTube downloads or account credentials are required.
