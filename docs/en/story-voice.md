# Preview and replace a voice clip

[Nepgear's second line](story-dialogue.md) has voice ID `000010020050001`. After you change the words to “Is this really the right place?”, the recording still says the original line. You can assign your own CRI HCA recording here. First check whether both language versions share the same file.

## Locate the recording

1. In [folder settings](settings.md), check **FFmpeg and FFprobe folder**. Both `ffmpeg.exe` and `ffprobe.exe` must be in the same local folder. Restart the manager after changing the path.
2. Open quest `1020`, scene `10020` and the second line. Below the text, verify **Voice ID 000010020050001**. [Inserting a pause](story-commands.md) changes the row number while preserving the voice ID.
3. Click **Original**. Wait for “Reading archive…” to clear. On build `11797782`, the original clip for this ID runs about 1.237 s. **Stop** interrupts playback. Hover over the status for the prepared file path.
4. Click **▶ Play**. If an override exists, you will hear it. The status identifies the version and shows the duration to the nearest millisecond.

The panel is hidden if the voice ID is missing or `0`. The replacement controls require an existing clip. For gameplay voice lines on a custom character, use [WAV in the hero wizard](hero-media.md).

## Check which languages use the clip

Studio pads the number on the left to 15 digits and looks in the archive's `Scenario` and `Skit` directories. The Russian interface uses the shared path. The English interface prefers `Language/EN` and falls back to the shared recording. For a given language, a matching `Patch` entry takes priority.

| Quest and original row | ID | Original resources |
| --- | --- | --- |
| `1020`, scene `10020`, Nepgear, row 22 | `000010020050001` | Both versions use `Game/Event/Scenario/00010020/000010020050001.hca`. An override at this path affects both. |
| `2090`, scene `20090`, IF, row 53 | `000020090130005` | The Russian interface uses the shared recording of about 6.763 s. English uses a clip of about 6.443 s from `Patch/101/Language/EN`. Two different takes require two assignments. |

An override targets the full archive path. Every line that refers to that path will use the replacement. For separate English and Russian takes in the Nepgear example, prepare different editions of the project.

## Assign an HCA

1. Prepare your own nonempty `.hca` file of up to 32 MiB. For example, call it `signal-en.hca`. The filename is up to you. Renaming a WAV or MP3 to HCA leaves its actual format unchanged.
2. Click **Replace…**, then **…**, and choose the file. If `Imports/Media` exists under the projects folder, the picker starts there. You can also paste a full path. Switching lines stops playback, collapses the panel and clears a pending file selection.
3. Click **Assign HCA**. Studio checks the format and attempts to decode the clip. Wait for **Replacement saved**. This command updates the media project immediately. Save dialogue text separately.
4. Compare **▶ Play** and **Original**, then enable **Audio** in [saved scene playback](story-player.md). Let the clip finish. Advancing to the next line cuts off the voice. If the clip only plays on its own, check for `DATABASE_SET_CHARA_VOICE_OFF` commands.

## Release or undo the replacement

Click **Replace… → Export media .svsmod**. The [shared media package](story-audio.md) includes all active voice, music and movie replacements in this project. If you also changed the words or pause, include the [dialogue bundles](story-dialogue.md) in the mod.

**Restore original** removes the override at the current path and saves the result immediately. Assigning a file identical to the original also clears the override. Check **▶ Play** and the duration. If the project has other assignments, export them again. If there are none left, remove the previous media package from the [profile](library.md).
