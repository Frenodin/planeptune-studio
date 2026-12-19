# Edit dialogue and preserve the voice reference

From quest `#1020`, open [scene #10020](story-quests.md). In the second line, Nepgear asks “Where are we?” For practice, replace it with “Is this really the right place?” Check the row number, voice and commands separately.

## Find the row

On **Dialogue**, check the first two lines. Histoire speaks first, then Nepgear. Under **By speaker**, expand Nepgear and choose `#22`. This is the script row before you insert any commands. The tree hides in narrow windows. Widen the window or use the main list. Drag the dividers to adjust list width and inspector height.

Check **Scene row 22** and **Voice ID 000010020050001**. **Copy ID** in the header copies the scene ID `10020`. **Source file** shows the asset path, `PathID` and bundle location. **Show scene file in Explorer** helps you locate the original bundle.

## Enter and check the text

1. Select the second line's contents in **Dialogue text**. Enter `Is this really the right place?` without quotation marks. Leave all other lines unchanged.
2. Open [**Layout RU/EN**](story-layout.md). With the same game fonts, expect a width of 1256 out of 2200 in the TALK 000 frame. Double-click the row to return to editing.
3. Click **Save changes** or press **Ctrl + S**. Under **Saved script**, find the updated text by its voice ID. To read it in context, click [**▶ Play saved**](story-player.md).
4. To add a pause before the line, select it and click [**Edit preceding commands**](story-commands.md). This button appears when the line has an associated command block.

Studio edits the resource corresponding to the interface language. For the Russian version, save and close the scene, switch the editor to Russian, reopen the same quest and find voice `000010020050001`. Enter `Мы точно там, где должны быть?..` in place of `Где мы?..`, check the layout and save. Both texts can coexist in one dialogue document. Editing only one language leaves the other version untouched.

## What to preserve

- Keep markup, substitution numbers, button tokens and formatting markers in their original order and quantity. For instance, if the original has `{0}`, `%d` or `#BUTTON`, verify those exact sequences after editing.
- A line break in the text box becomes `\n` in the script. The layout check compares breaks with the original and reports missing or added ones. It also flags empty lines.
- Enter normal punctuation. A comma in Russian text may appear as `，` in a saved command. This keeps it inside the text field. English uses the same approach with `；`.
- In the dialogue view, the speaker and voice identify the line. Rewriting the words does not create a new audio recording. To hear the original and assign a different file, use the [voice panel](story-voice.md).

## Three ways to restore text

| Command | Result |
| --- | --- |
| Revert edits | Restores the selected line to its last saved project text. |
| Restore original text | Inserts the text from the game. Hover to see the original. Click **Save changes** afterwards to remove a saved edit. |
| Recover draft | Appears when a backup draft exists and no edits are pending. Restores lines and blocks if the source script and entry counts match. |

**Back**, **Esc** or **Alt + ←** close the scene. Studio asks for confirmation if changes are pending. If another window has already saved the same line, copy your version into a temporary note, reopen the scene and compare both texts. If the source bundle has changed, verify the build and `PathID`.

## Export

**Save changes** stores all edited dialogue and command blocks in this scene together. The status shows the total number of edits across the document, including other scenes. Hover for the path. New projects normally use `Dialogue/Dialogue.svsdialogue.json`. Older ones may keep `Диалоги/Диалоги.svsdialogue.json`.

After saving, click **Export .bundle → Export folder**. Studio builds all modified assets in the document. For this example the Russian resource goes to `event_scenario_00010020_assets_all.bundle` and English to `event_scenario_00010020_en_assets_all.bundle`. Studio reads the text back from the new bundles and compares it with the project. Voice replacements have a separate package.
