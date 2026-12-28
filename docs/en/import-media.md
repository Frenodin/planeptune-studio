# Audio, voices and video from other games

Use the importer to audition a track, preview a movie and save the selected resource in `Imports/Media` under the projects folder. To use it in SvS, assign the file to a hero event or replace a specific entry in the game editor.

## Set up playback

In **Settings → General → Folders → FFmpeg and FFprobe folder**, select a local folder containing both `ffmpeg.exe` and `ffprobe.exe`. Verify the path and apply your changes. Restart the manager if an already open editor cannot see the tools. Bink 2 has an additional requirement below.

For the 21 editions listed below, **Audio and video** opens the media library. For [Producing Perfection](import-pp.md), use the Audio category in the file browser. Older builds called it **Sound banks** for Re;Birth, VII and Sega Hard Girls. Click once and wait for the bank tree on the left. Choose **All files** to return to the file list.

1. Search for a cue name, a filename or an address with a number. The tested copies have 217,790 entries labelled by XACT banks and ACB cue sheets. When no name is available, check the path, number and duration.
2. Select a row. Look for **Preview** and the volume slider on the right. A bank with several tracks offers a list once Studio has read it. Turn the volume down before auditioning a sound effect.
3. Check the language folder and listen to a sample. Studio infers the language from the path. Some voice lines have only a general audio label.

| What to listen for | Where to search | What to check |
|---|---|---|
| A short battle line | Re;Birth1, `voice/battle/00020101.hca` | Playback lasts 1.6 seconds |
| DLC jingles | Re;Birth3, `jingle/00004.at9` and `jingle/02005.at9` | Two ATRAC9 tracks, about 40 and 60 seconds long |
| Menu sounds | `sys_auto_skip` in Action Unleashed and `CANCEL` in MegaTagmension | Both games have a `se_common.wsb` bank. Check the game and cue name |
| English voice line | Hyperdevotion Noire, `Voice/en/001_000_001.snd` | Check the `en` folder and click **Preview** |
| Audio inside an effect | Neptunia (2010), `effect/Main/00041001/main.CL3/000/SE0.ahx` | The player uses a temporary WAV |
| Music from VIIR | `finalizedWin64/SOUND/BGM00.xwb#0` | `#0` belongs to that particular bank |

## Pick one track out of three

1. In [Re;Birth2](import-rebirth2.md), use the regular file list and enter `351710/data/GAME200000.pac#2744`. Verify `model/chara/051/sound/004.acb`.
2. Click **Preview**. The bank for Uni's normal form has three entries. Select `#1` labelled `F2 · F3`. This is one track with two labels. Compare it with `#0 F1` and `#2 J1`.
3. Use **Pause** and **Resume** on the current track. The sliders control position and volume. Selecting a different entry stops playback. Click **Preview** for the new track.
4. Return to `#1` and click **Import media**. If you skip the preview, choose a number in **Audio track**. Studio saves only the selected entry.
5. Click **Copy path**. Open the file's folder and check its extension. Audio usually becomes 16-bit PCM WAV at 48 kHz. If the track is HCA, Studio also saves the `.hca` alongside it.

For a longer test, click **Audio and video**, enter `351710/data/SOUND.xwb#1` and check for 163.59 seconds, two channels and 48,000 Hz. Seek near the end and press **Stop**. There is no need to save a file for this test.

## Choose the soundtrack for a movie

In **Riders VS Dogoos**, click **Audio and video**. Search for `MOVIE_000.CPK#10` and check that the path ends in `Movie~/EN/ED/00001/00001.usm`. This video contains the closing credits. Click **Preview** and wait for the menu on the right. One movie and two soundtracks give you six choices.

| Selection | What **Import media** saves |
|---|---|
| **Original · default audio** | Original container with all streams. The player starts on the first track |
| **Video** and number 1 or 2 | MP4 with the selected soundtrack |
| **Video without audio** | Silent MP4 |
| **Audio only** and number 1 or 2 | WAV with the selected soundtrack |

Choose **Audio only · 2**, click **Preview** again and seek halfway through. The track lasts about 29 seconds. If you want the music, import it in this mode. If you want the original movie, switch back to **Original** first. Silent movies have no soundtrack selector.

## Distinguish files that share a name

In **Sega Hard Girls**, search for `dl01.cpk/voice/event/90020001.at9`. Each of `DLC_EN`, `DLC_JP` and `DLC_CN` contains a pack with 88 entries. Check the complete address. In Re;Birth1, 1,949 audio entries in CPK containers are byte-for-byte copies of files in the outer PACs. Each copy keeps its own ID.

In **VII**, look for `skill/53001/main.cl3/014/Fullauto.acb` in `DLC/DLC000000000000300000.pac#603984910`. Searching by the outer extension alone can miss banks like this one. The VII add-ons contain 940 separate banks and another 500 inside CL3 files, with 2,991 playable tracks between them.

## Movies and special formats

**Preview** plays a temporary copy. Studio picks the saved extension from the actual file format. In the tested Re;Birth2 copy, for example, `logo/if_logo_vita.usm` starts with `KB2` and saves as `.bk2`. For Bink 2 playback, Studio looks for a compatible local `bink2w64.dll` version 2.7f or 2.7i in the game root or `resource/bin`. Studio verifies the library and does not ship it.

In [the first Neptunia on PS3](import-ps3.md), an AHX track saves as `.ahx`. Studio creates a temporary WAV for playback. Hyperdevotion Noire can use `.movie` for WMV. If the indexed and saved extensions differ, use the saved file's format.

XWB tracks have a 128 MiB limit. For PAC entries, Studio checks the entry number and a 512 MiB limit. Other sources allow audio entries up to 128 MiB and video up to 4 GiB. Additional limits may apply to compressed entries.

## Media checks by edition

The full decode check covers all audio and video in the tested copies. Every audio track played through the decoder to its end, and every video frame decoded. Additional interface checks opened 209 audio examples and 42 movies. Check the target file's format separately before replacing it in SvS.

**Tracks** counts sounds within banks. **Movie audio** counts only soundtracks inside movies. Of the movies, 570 are silent, 2,078 have one track and one has two. **Frames** helps distinguish short bumpers from longer videos. The counts include separate copies in different archives and language folders.

| Edition | Media entries | Tracks | Movies | Movie audio | Frames |
|---|---|---|---|---|---|
| [PC · Re;Birth1](import-rebirth1.md) | 33,780 | 60,529 | 8 | 8 | 11,897 |
| [PC · Re;Birth2](import-rebirth2.md) | 32,773 | 50,821 | 16 | 16 | 27,296 |
| [PC · Re;Birth3](import-rebirth3.md) | 45,105 | 70,057 | 10 | 10 | 19,705 |
| [PC · Megadimension VII](import-vii.md) | 45,378 | 63,394 | 55 | 29 | 41,032 |
| [PC · Sega Hard Girls](import-shg.md) | 18,575 | 27,356 | 26 | 25 | 61,434 |
| [PC · Game Maker R:Evolution](import-game-maker.md) | 15,370 | 15,636 | 11 | 11 | 34,372 |
| [PC · Riders VS Dogoos](import-riders.md) | 2,491 | 2,569 | 12 | 12 | 15,363 |
| [PC · Action Unleashed](import-action-u.md) | 12,579 | 12,575 | 4 | 4 | 6,888 |
| [PC · MegaTagmension](import-megatag.md) | 20,848 | 20,843 | 5 | 4 | 7,153 |
| [PC · Ninja Wars](import-ninja-wars.md) | 2,699 | 4,729 | 8 | 8 | 28,576 |
| [PC · Hyperdevotion Noire](import-noire.md) | 13,074 | 13,068 | 6 | 6 | 13,714 |
| [PC · Virtual Stars](import-virtual-stars.md) | 13,663 | 12,353 | 1,857 | 1,849 | 841,744 |
| [PC · 4 Goddesses Online](import-4go.md) | 10,249 | 14,198 | 11 | 11 | 34,300 |
| [PS3 · Neptunia (2010)](import-ps3.md) | 15,749 | 15,734 | 15 | 4 | 12,843 |
| [PS3 · mk2](import-mk2.md) | 18,095 | 21,357 | 13 | 5 | 9,341 |
| [PS3 · Victory](import-victory.md) | 25,715 | 35,037 | 15 | 9 | 27,221 |
| [PS5 · ReVerse](import-reverse.md) | 30,486 | 74,127 | 12 | 11 | 9,875 |
| [Switch · Sisters VS Sisters](import-switch.md) | 19,198 | 19,462 | 4 | 4 | 17,460 |
| [Switch · Unlimited](import-unlimited.md) | 15,293 | 15,157 | 470 | 2 | 69,113 |
| [PC · Super Neptunia RPG](import-super-rpg.md) | 15,456 | 15,439 | 17 | 13 | 33,161 |
| [PC · Megadimension VIIR](import-viir.md) | 42,635 | 58,205 | 74 | 39 | 125,218 |
| **Total** | **449,211** | **622,646** | **2,649** | **2,080** | **1,447,706** |

## Assign the result in SvS

- For a voice line up to 30 seconds, open **Portraits and voice** in the hero project. Choose a form, **Voice** and an event. Select a 16-bit PCM WAV, click **Assign** and **Play**, then save the hero. See [lip sync](import-motion.md) for mouth animation.
- For music or a sound effect, open **Game editor → Music, sound and video**. Choose the destination entry and, for an effect, the track. **Replace** accepts CRI HCA up to 32 MiB. An ordinary WAV from XWB cannot be assigned directly here.
- For a movie, select the target in **Movies** and click **Replace**. Studio copies compatible USM files directly. Conversion from MP4, MKV and other supported formats has limits of 10 minutes and 1 GB, with 30 fps and stereo output. Compare with **Original**. Use **Reset override** to remove an assignment.

**Export media .svsmod** packages your overrides. Check the contents before installing. Importing individual files does not unlock the [gallery](import-gallery.md) in the game.
