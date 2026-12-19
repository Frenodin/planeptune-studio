# Stage a scene with a nested choice

[Signal Check](story-custom.md) starts with two answers. The second offers two more, giving three paths to a shared ending. Only the first path should give the player Healing Grass.

## Navigate the branches

Above the action list are **Opening**, A, B and **Shared ending**. These buttons apply to the whole scene. The A and B captions come from the quest fields. Hover over a shortened caption to see it in full. The number beside it counts actions in that branch, excluding its children. The total is at the bottom of the window.

Choose a branch, select an action type in the lower part of the left pane and click **+ Add**. The action appears at the end of the list. Select it to fill the fields on the right. **↑** and **↓** reorder actions within a branch. Drag the vertical divider to resize the list and the horizontal one to adjust the image above the fields.

## Stage the opening

Start with record `84327` and the answers “Reply” and “Change frequency”. For every line in this example set **Speaker** to `Dispatcher`.

1. **Opening** already has a blank **Line**. Select it and enter `The signal is fading. Can you hear me?`. Adding another line and leaving the first one blank will prevent you from applying the storyboard.
2. Add **Camera shot**. Set X to `96`, Y to `-54`, **Zoom, %** to `115` and **Transition, ms** to `400`. Select the first line and then the shot to compare the backdrop. The image zooms in and shifts right and down.
3. Add a **Wait** of `600`. This is 0.6 seconds. The storyboard takes whole milliseconds. [Manual commands](story-commands.md) use seconds.

The backdrop uses the most recent shot up to and including the selected step. If the branch has no shot yet, the last opening shot is used. The panel shows the resulting position. Verify camera movement and duration separately in the script.

## Fill the paths

### Answer A

Click the top **A** button. Add a **Line** with `Loud and clear. Pick up the parcel.`. Add **Give item** and set **Item ID** to `100001` and **Amount** to `2`. This gives the item after the line and before leaving A. Putting this action in the shared ending would give the reward on every path.

### Answer B

1. Click the top **B** button. Add **Choice**. Change the two captions on the right to `Try again` and `Leave a note`.
2. Click **A →** beside the first choice field. Add the line `I can hear you now!`. Click **↑ Parent choice**.
3. Click **B →** beside the second choice field. Add the line `I found your note.`. Click **↑ Parent choice** to go back.
4. The choice inside the main B branch is selected. In the same list, add the line `Request received.`. Both child branches return to this step.

The arrows beside choice fields open child branches. The top A and B buttons always open the main branches. If you see “Loud and clear” instead of two child options, return to the main B branch, select the choice and click the arrow on the right.

### Shared ending

Add one line to **Shared ending**, `Signing off.`. Expect counts of **Opening 3**, **A 2**, **B 2** and **Shared ending 1**. Each child branch contains one more action. The bottom of the window should read **Scene actions 10**.

Click **Apply to quest**, then **Save** in the record form. **← Back** and Esc close the storyboard without transferring new edits to the form. To remove just a choice, clear the actions from both child branches and then delete the choice. Start with the deepest choices.

## Check every path

After [exporting tables](story-custom.md), both files for scene `80084327` should have 60 command rows with six dialogue lines. Open a copy as plain text and count `eSTART` as row one. Each `eROUTE_JUMP` resumes execution after the `eROUTE_LABEL` with the same number.

| Choice | Dialogue and reward rows | Expected result |
| --- | --- | --- |
| Reply | 9 → 24 → 26 → 54 | One `DATABASE_ITEM_ADD` for `100001 × 2` on row 26, then the ending. |
| Change frequency → Try again | 9 → 39 → 49 → 54 | “I can hear you now!”, the request acknowledgement and the ending. |
| Change frequency → Leave a note | 9 → 44 → 49 → 54 | Reply about the note, the request acknowledgement and the ending. |

On rows 11 and 12 the shot becomes scale and position commands. The time argument in each is `0.4`. Row 14 waits for `0.6`. These numbers assume music is enabled and all example actions are present. After reordering, identify the commands and labels by their purpose.

## Storyboard limits

| Action | Accepted values |
| --- | --- |
| Line | Speaker up to 48 characters, text from 1 to 1000 characters. Whitespace alone is invalid. A line break becomes `\n`. |
| Wait | 1–60000 ms. |
| Camera shot | X from −1920 to 1920, Y from −1080 to 1080 pixels. Zoom 50–400%, transition 0–30000 ms. |
| Give item | Existing item ID from 1 to 99999999, including project items. Amount 1–999. |
| Choice | Two distinct nonempty answers of up to 80 characters each and at least one action on each side. The editor allows up to 31 Choice actions. Including the main choice, the limit is 32 choices and 16 levels of nesting. |

A scene takes 1 to 250 actions. Include at least one line in the opening. Speaker names in a custom storyboard appear as text. There is no voice or model assignment field here. The panel lets you check the backdrop and text one step at a time. For existing game scenes with actors and recorded dialogue, use the [dialogue editor](story-dialogue.md) and [scene player](story-player.md).
