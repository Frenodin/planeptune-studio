# Replace a movie for one language

This build has four variants of `Game/0001.usm`. Replace the English one while preserving the shared file and both Chinese versions. Use your own five-second MP4 title card with a brief audio cue at the start. The cue helps verify that the right track plays in sync with the picture.

## Locate the exact path

1. In the sidebar click **Music, sound and video**. Choose **Movies** in the top list.
2. Enter `Game/0001.usm`. Select **USM · Game/0001.usm EN**. Check the path on the right for `Assets/Project/AppData/Language/EN/Game/Movie/Game/0001.usm`. The shared entry has no `Language/EN` component.
3. Click **▶ Watch** or double-click the entry. Wait for preparation. Seek near the end, check the last second and click **Stop**. Volume, pause and seeking work the same way as for [music](story-audio.md).
4. If you want to compare the shared version, do so before choosing the replacement file. Changing rows clears the field. Return to the English path afterwards.

For playback Studio prepares a 960-pixel-wide MP4 in `Media/Preview` with the first video stream and the first available audio stream. The package uses the full-size USM. For the first preview of a long movie, allow space for the source USM and the preview copy.

## Choose an import method

| Available source | What to do |
| --- | --- |
| Your MP4 or another ordinary video file | Put `lake-intro.mp4`, for example, in `Imports/Media` under the projects folder. Studio converts the video to match the target. For this example 1920 × 1080 at 30 fps is a useful starting point. |
| Compatible CRI USM | Select the file directly. Studio checks and stores it without re-encoding. Its stream layout must match the original. |
| USM made for a different entry | Compare the formats below. If they differ, choose your editing master and let Studio convert it for the target path. |

The **…** picker lists `.usm`, `.mp4`, `.m4v`, `.mkv`, `.webm`, `.mov`, `.avi`, `.mpg`, `.mpeg`, `.wmv`, `.bik`, `.bk2` and `.ts`. The extension alone cannot guarantee that your [FFmpeg build](settings.md) supports the streams. Use a local file.

1. Click **…** and select the title card or paste its full path into the field. Double-check the target language.
2. Click **Replace**. Wait for validation and conversion to finish. The window is temporarily disabled while writing.
3. Look for a dot beside the title and **Override active** in the status. Click **▶ Watch**. For a five-second clip at 30 fps, expect 150 frames, the audio cue at the start and an ending near `00:05`.
4. Click **Original** to compare. Check that the shared `Game/0001.usm` has no dot if you left it untouched before.

A movie replacement leaves launch commands and [scene subtitle rows](story-dialogue.md) unchanged. If your card is shorter than the original, check the timing of any related events separately. The [scene player](story-player.md) does not play the movie itself.

## What conversion does

The source file and the resulting USM each have a 1 GiB limit. For ordinary video, the limit is 10 minutes or 18000 frames at 30 fps. Studio takes the first video stream, preserves the aspect ratio, fits the picture into 1920 × 1080 and pads it where necessary. H.264 adds another 8 lines at the bottom to reach a height of 1088.

| Path ending on build `11797782` | Video codec and dimensions | Language variants |
| --- | --- | --- |
| `Game/0001.usm` | H.264, 1920 × 1088 | Shared, `EN`, `CN_S`, `CN_T` |
| `Game/1001.usm` | MPEG-1, 1920 × 1080 | `JP`, `EN`, `CN_S`, `CN_T` |
| `ED/00001.usm` | MPEG-1, 1920 × 1080 | `JP`, `EN`, `CN_S`, `CN_T` |

All these variants run at 30 fps with one ADX audio stream. Ordinary video conversion uses the first audio track, resamples to 48 kHz stereo and trims or pads with silence to match the video frames. If audio is absent, Studio adds silence. For a multilingual editing master, put the intended track first.

## Export and restore

**Export media .svsmod** combines this override with all other active assignments. Check the [package contents and size limit](story-audio.md). To remove just your title card, select the same **EN** path and click **Reset override**. Verify the **Original asset** status and watch again.

If Studio reports “Codec, resolution, frame rate or audio tracks do not match”, check the target row. Files `0001` and `1001` use different heights and codecs. If even the original fails to play, check USM support in FFmpeg and FFprobe, free disk space and access to the source archive.
