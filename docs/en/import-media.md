# Audio, voices and video from other games

Use the importer to audition a track, preview a movie and save the selected resource in `Imports/Media` under the projects folder. To use it in SvS, assign the file to a hero event or replace a specific entry in the game editor.

## Set up playback

In **Settings → General → Folders → FFmpeg and FFprobe folder**, select a local folder containing both `ffmpeg.exe` and `ffprobe.exe`. Verify the path and apply your changes. Restart the manager if an already open editor cannot see the tools. Bink 2 has an additional requirement below.

| Edition | Where to select a file |
|---|---|
| Re;Birth1–3, VII and Sega Hard Girls | **Sound banks** for XWB entries. The regular file list offers individual ACB, HCA, ADX, WAV, OGG, USM, MP4, WMV, BIK and BK2 entries when present in the archives |
| Other 14 sources | **Audio and video** for game archives and loose media |
| Return to models or tables | In media mode, click **All files** |

XWB rows show the track number, duration, channels and sample rate. The bank name or path determines the role. A spoken line may appear in the general **Audio** category. The language label comes from individual path components. **Language unknown** means Studio found no matching label.

## Pick one track out of three

1. In [Re;Birth2](import-rebirth2.md), use the regular file list and enter `351710/data/GAME200000.pac#2744`. Verify `model/chara/051/sound/004.acb`.
2. Click **Preview**. The bank for Uni's normal form has three entries. Select `#1` labelled `F2 · F3`. This is one track with two labels. Compare it with `#0 F1` and `#2 J1`.
3. Use **Pause** and **Resume** on the current track. The sliders control position and volume. Selecting a different entry stops playback. Click **Preview** for the new track.
4. Return to `#1` and click **Import media**. If you skip the preview, choose a number in **Audio track**. Studio saves only the selected entry.
5. Click **Copy path**. Open the file's folder and check its extension. Audio usually becomes 16-bit PCM WAV at 48 kHz. If the track is HCA, Studio also saves the `.hca` alongside it.

For a longer test, click **Sound banks**, enter `351710/data/SOUND.xwb#1` and check for 163.59 seconds, two channels and 48,000 Hz. Seek near the end and press **Stop**. There is no need to save a file for this test.

## Movies and special formats

Preview uses a temporary file. Studio prepares an MP4 for its player. **Import media** retains the original video in its container. In the tested Re;Birth2 copy, for example, `logo/if_logo_vita.usm` starts with `KB2` and saves as `.bk2`. For Bink 2 playback, Studio looks for a compatible local `bink2w64.dll` version 2.7f or 2.7i in the game root or `resource/bin`. Studio verifies the library and does not ship it.

In [the first Neptunia on PS3](import-ps3.md), an AHX track saves as `.ahx`. Studio creates a temporary WAV for playback. Hyperdevotion Noire can use `.movie` for WMV. If the indexed and saved extensions differ, use the saved file's format.

XWB tracks have a 128 MiB limit. For PAC entries, Studio checks the entry number and a 512 MiB limit. Other sources allow audio entries up to 128 MiB and video up to 4 GiB. Additional limits may apply to compressed entries.

## Assign the result in SvS

- For a voice line up to 30 seconds, open **Portraits and voice** in the hero project. Choose a form, **Voice** and an event. Select a 16-bit PCM WAV, click **Assign** and **Play**, then save the hero. See [lip sync](import-motion.md) for mouth animation.
- For music or a sound effect, open **Game editor → Music, sound and video**. Choose the destination entry and, for an effect, the track. **Replace** accepts CRI HCA up to 32 MiB. An ordinary WAV from XWB cannot be assigned directly here.
- For a movie, select the target in **Movies** and click **Replace**. Studio copies compatible USM files directly. Conversion from MP4, MKV and other supported formats has limits of 10 minutes and 1 GB, with 30 fps and stereo output. Compare with **Original**. Use **Reset override** to remove an assignment.

**Export media .svsmod** packages your overrides. Check the contents before installing. Importing individual files does not unlock the [gallery](import-gallery.md) in the game.
