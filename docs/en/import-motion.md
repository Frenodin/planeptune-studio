# Motion and facial expressions

To check a motion, choose a character profile and a specific form. The **Motion** panel lists clips the source reader associates with that form. Use **▶ Preview** next to the clip to inspect the result.

## Play a motion on Uni

1. In [Re;Birth2](import-rebirth2.md), choose **Select character… → #8 · Uni → Base**.
2. Set **Motion → 103**. Leave **Face pose ID** at `0`. Enable **Blink and lip sync**.
3. Click **▶ Preview** and open **Tracks**. The tested `model/chara/051/motion/103.cl3` produced 20 frames at 30 fps, 50 mapped tracks and 10 facial states. These figures come from preparing the preview with automatic bone mapping.
4. Return to the timeline. Pause the clip and click **◀** and **▶** to step between frames. Select **0.25×** and **Loop** to inspect fingers and sleeves.
5. Compare the **Rest pose** with the clip and inspect the character from the side. To check another motion, close the viewer, choose a different code and preview it again.

### If you found the file first

In Re;Birth1–3, VII and Sega Hard Girls, base-game `model/chara/<number>/motion/<code>.cl3` entries offer **Find skeleton**. Look up `351710/data/GAME200000.pac#2718`. Studio matches the folder against profile forms and checks that code `103` is listed for the form. Choose a profile if several match. Click **▶ Preview** to play it.

The button handles three- and four-digit motion numbers in the base game. A file such as `skill/06107/main.cl3` contains [commands](import-data.md) and opens in the data viewer. In other sources, start with the character list.

## Read the timeline and report

- **Copy clip ID** places the selected motion code on the clipboard. In this example it is `103`. Keep the game, profile and form alongside the code, since another folder may use the same code.
- **Play / Pause**, the slider and **Loop** control playback. Speeds range from 0.25× to 2×. Frame stepping pauses playback.
- **Tracks** shows mapped track count, frame rate, frame count and facial states. Certain formats report unmatched joints, helper joints, incomplete rotations and skipped channels. An incomplete axis can leave a joint at its rest pose.
- The effect name and percentage button jumps to the linked frame. The report lists the path and frame number. This checks timing. The final appearance of particles in combat needs a separate check.
- If a shoulder or wrist distorts, compare against the rest pose and inspect [bone mapping](import-bones.md) where available.

## Test expressions and voice

Face pose and **Blink and lip sync** controls are available for Re;Birth1–3, VII, Sega Hard Girls, mk2, Victory and ReVerse. Available poses depend on the form’s `face.anm` and images. Start with `0`. This number selects a facial pose independently of the motion frame.

With six or ten states available, **Demo** appears in the viewer. Choose open eyes and then a blink with the same mouth number. The report lists missing or identical states when cells coincide. Try a different pose or disable animated expressions.

Click **Voice…** and choose a PCM16 WAV file, mono or stereo, 8–48 kHz, up to 30 seconds and 6,000,000 bytes. During playback the mouth responds to the signal level. **Stop** restores manual selection. To use the line in-game, [assign it separately](import-media.md).

## Keep the result

For a single field clip, keep the desired form and motion selected and click **To hero wizard**. Changing the form resets the motion to **SvS** and the pose to zero. Choosing a new clip resets the single combat assignment.

After export and package activation, `Ctrl+M` plays the controlled hero’s assigned motion on the field when controls are available and no battle or event is running. For a clip with a trajectory, the wizard’s **In place** option affects displacement. SvS handles movement in combat. Use [combat assignments](import-combat.md) for attacks or several moves.

The internal `.svsanim` clip is checked before export. Limits include 2–3,600 frames, up to 61 seconds and up to 4 MiB including expression images. If extra facial poses push the clip over the size limit, the result can use six states.

## Inspect lip sync frame by frame

In a build from `main`, open **Import from other games** and select Re;Birth1. Find `voice/battle/lip/00010101.lip` and click **View data**. The first six of its 55 rows describe the file. The remaining 49 are mouth samples. You can inspect them without the voice recording.

1. Return to the entry and click **Motion tracks**. Select **Label SLT**. The first value is 1. The source row below the chart shows the timecode `00:00:00` and the label `SLT`.
2. Click **Play** or click a point on the chart. Switch to **Label A** to find frames marked with that vowel. A high step indicates that the selected label is active. A low step means a different label is active. The height of the step does not measure loudness.
3. Expand **Keys and control points** to see the time in seconds and the value for each sample. The original timecode gives minutes, seconds and the frame within that second. All tested files use 60 frames per second.

The viewer lists 13 tracks. Six show the labels `A`, `I`, `U`, `E`, `O` and `SLT`. Three show the original codes `C`, `V` and `S`. The last four preserve the original numeric fields. You can read the timing without playing speech or animating a face. Check the language and archive when looking for a voice line in the [media library](import-media.md). The name in a LIP header may differ from the filename.

### Why durations differ

- In Re;Birth3, open `voice/event/lip/51230029.lip`. The first sample has timecode `00:01:13`, frame 73 when counting from zero. The chart shows all 276 recorded frames. The file `voice_en/event/lip/90210017.lip` contains a single sample.
- In VII, the header of `voice_en/chara/lip/000522703.lip` indicates six frames. The file contains eight rows of labels. The viewer shows all eight and explains the difference.
- In Virtual Stars, open `002/a15be242-78f0f4ac.txt#106`. This archived TXT file contains 94 frames of lip sync data. For regular subtitle TXT files, click **View data**.
- In VIIR, open `052/FACIAL/aca18ae9-78f0f4ac.lip#6319`. It contains eight frames. The adjacent `.envelope` file holds a separate 120 Hz voice envelope.

We checked 195,967 files from Re;Birth1–3, VII, Sega Hard Girls, Virtual Stars, mk2, Victory, ReVerse and VIIR. The data had one extra frame in 7,519 files and two in 27,679 files.
