# Audition sound effects and replace music

Open **Music, sound and video** in the editor sidebar. Find `BGM #008` for the [lakeside scene](story-custom.md), compare two door sounds and check what goes into a media package. Build `11797782` lists 53 music tracks, 444 sound banks and 12 [movie variants](story-movies.md).

## Prepare the player

In **Settings → Folders**, check the [FFmpeg and FFprobe folder](settings.md). Select a local directory containing `ffmpeg.exe` and `ffprobe.exe`. Restart the manager after changing it. HCA playback requires a build that decodes HCA and a writable project folder.

Drag the divider beside the list to make it wider. Drag the horizontal divider above the timeline to resize the playback area. Switching categories clears the search. Selecting a different entry stops playback and clears the replacement path.

## Find and compare music

1. Select **Music** and type `008`. The leading `#` is optional. Search matches names and internal paths, ignoring case. Typing just `8` also matches other numbers.
2. Select `BGM #008`. Check the end of the path at the upper right for `Game/Sound/Bgm/008.hca`. Click **▶ Play** or double-click the entry. The first play prepares a WAV. The original runs about 2 min 41 s.
3. When duration is available, click the timeline or drag its slider. **Pause** changes to **Resume**. The **Volume** slider adjusts playback in this window. **Stop** closes the current source and resets the clock.
4. To use the existing track, choose this number in the **Music** field of a custom quest. In an existing scene, `eSOUND_BGM_PLAY` takes `8` as the argument. Replacing the track itself affects every part of the game that uses this path.

For your own music, click **…**, choose a nonempty CRI HCA of up to 32 MiB and click **Replace**. Prepare the file in this format in advance. After validation, a dot appears before the title and the status reads **Override active**. **▶ Play** opens your version, while **Original** plays the source. Click **Reset override** to undo the assignment. Both changes are saved immediately.

## Compare two door sounds

1. Choose **Sound effects** and search for `SystemSE`. Select the bank ending in `Game/Sound/Se/SystemSE.acb.bytes`. Wait for **Tracks · 43**.
2. On the right, select `#10 NEX_se_202105_153_DoorOpen03`. Double-click the track or click **▶ Play** to hear the door open, about 0.86 s.
3. Compare it with `#11 NEX_se_202105_154_DoorClose05`, about 1.21 s. For a very short interface sound, choose `#3 NEX_se_15_cursor`.
4. For comparison with a scene sound, search for `Event00040190`. This bank has 53 tracks on this build. The new bank's `#10` refers to a different sound.

The search box on the left matches banks. Look for individual tracks in the list on the right after the bank loads. One embedded sound can have several names. Unmatched names appear as `AWB #` followed by the number. “No embedded sound” applies to the selected bank. Sound effects are playback-only here. HCA replacement controls are available for music and [dialogue voice clips](story-voice.md).

## Export the complete set

**Export media .svsmod** includes every active assignment in the project. For example, overriding `BGM #008`, shared voice `000010020050001` and one English movie gives three entries. Selecting a category or applying a filter leaves the full set intact. Check that you want all three in one package.

| Location | Contents |
| --- | --- |
| `Media/Media.svsmedia.json` | Full paths of the targeted resources and hashes of the new files. |
| `Media/Assets` | Copies of assigned HCA and USM files named by content. Keep these alongside the JSON when moving a project. |
| `Media/Preview` | Prepared WAV and MP4 files, sometimes a source USM for playback. The preview cache is excluded from the package. |
| `local.svs.studio.media-1.0.0.svsmod` | Output package with `StudioMedia.dll`, archive `Resources/media.cpk` and path list `Resources/paths.json` under `BepInEx/plugins/StudioMedia`. |

The combined size limit for assigned files is 2000 MiB. Studio checks the new archive's paths and contents and verifies the package. The output path appears at the bottom. The package name and version are fixed. Exporting a changed package to the same folder replaces the previous file. Use [project versions](project-versions.md) and separate output folders to keep alternatives.

Open the [mod library](library.md), check ID `local.svs.studio.media` and [review the plugin](trust.md) before importing it into a profile. After clearing all assignments, an empty package cannot be exported. Remove the old version from the profile and [apply the new selection](deployment.md). If Studio reports a `SHA-256` mismatch, check the build and source. For a missing copy under `Assets`, use [resource relinking](project-relink.md).
