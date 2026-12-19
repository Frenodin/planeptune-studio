# Portraits, voice and lip sync

Each override in the hero wizard belongs to a specific form and purpose. For [Vega](hero-wizard.md), you can change the normal portrait and the voice line for opening the map while keeping the original HDD voice.

## Prepare the files

| Asset | Supported input |
| --- | --- |
| Face, Card, Damage and Defeat | PNG, each side from 32 to 4,096 pixels |
| Voice line | 16-bit PCM WAV, mono or stereo, 8–48 kHz, up to 30 seconds |
| Size | Up to 16 MiB per source file and 128 MiB across all assigned PNG and WAV files |

For this example, prepare your own 512 × 512 PNG and a short recording of “Let’s check the route” as a 48 kHz WAV. Use a recording at least 0.6 seconds long for the timing example below.

## Assign a portrait and a voice line

1. Open the hero project and the **Portraits and voice** tab. Choose **Normal** and **Face**, browse to the PNG with **…**, then click **Assign**. Check the image on the right and the new entry under **Overrides**.
2. Fill in **Card**, **Damage** and **Defeat** separately if needed. HDD has its own slots. NEXT offers only a face portrait, included in the export when a NEXT model is present.
3. Return to **Normal**, select **Voice**, then choose `304 DUNGEON_MAP_OPEN`. Check the event code before browsing for a file. Switching a form or event clears the path box.
4. Select the WAV with **…** and click **Assign**. Check the duration and sample rate in the status line. Click **Play**. To return to an override later, click its entry on the left.

Empty slots use inherited resources or the form’s main portrait. Jumping uses a separate event, `302 DUNGEON_JUMP`. Assigning a line to #304 leaves other voice events alone.

## Adjust mouth movement

Select the assigned line and click **Lip sync…**. The editor derives initial movement from the audio level. Add manual ranges where you need a correction.

1. Drag over the graph or set **Start, ms** to `100` and **Length, ms** to `120`. Choose mouth level `3` and click **Play range**. Adjust the timing to match the sound, then click **Add**.
2. Click **New range**. For a pause, try start `400`, length `80` and level `0`. Click **Add**. Level 0 closes the mouth, while 4 opens it fully.
3. To revise a range, select its row and click **Update** after editing. **Delete** removes the manual value. Automatic movement remains active outside manual ranges.
4. Click **Done**, then **Save** in the wizard. Reopen the project and check the line and range list. Rebuild the [hero package set](hero-wizard.md) after editing.

Start and length use 20 ms steps. The shortest range is 20 ms. Ranges may touch but cannot overlap or extend past the end of the recording.

## If an override disappears

**Reset** removes the selected override together with its manual timing. Replacing the WAV with different audio also clears its old timing. Restore the file and timing from a project backup, or revert unsaved edits before saving.

The files are stored by checksum in `Heroes/Assets`. If a file is missing, restore the folder from the project backup or assign the source again. Playback in the wizard checks the WAV. Visible mouth movement in the game depends on the model’s facial animation support.
