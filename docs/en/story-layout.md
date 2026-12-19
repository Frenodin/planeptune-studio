# Compare Russian and English dialogue in the game frame

**Layout RU/EN** helps you spot clipped rows and lost substitutions before export. It compares the current text draft with the saved version of the other language. To compare two new translations, save one of them first.

## Check a specific pair

1. Open [Nepgear's second line](story-dialogue.md) in scene `10020` and enter the practice replacement. Go to **Layout RU/EN**, choose **All lines** and **TALK 000 · 2200 × 390**. Wait for the calculation or click **Check**.
2. Find Nepgear at original row `22`. If you have already saved the [pause](story-commands.md), look for her text at row `24`. The original scene has 37 language pairs.
3. Select the entry. Details for each language show the number, speaker, command, dimensions, width of each row and text. An edited line also shows **Original**.
4. Click **Game preview**. Switch between **RU** and **EN** to compare the speaker name and the end of the line against the scene background. **Back** or Esc closes the preview. Double-click the row or use **Edit line** to return to the current language's text field.

With the same font files, the measurements for this pair round up as shown in the editor.

| Version | Original | Practice replacement | Three consecutive copies of the new text |
| --- | --- | --- | --- |
| RU | 441 | 1598 | 4794 |
| EN | 673 | 1256 | 3767 |

To produce a `LEN` message, repeat the new text three times without spaces between copies and click **Check** again. Under **Issues**, find the width error on the first row. Return to one copy before saving. The calculation uses glyph widths, so a character count alone gives little indication of fit.

## Select the right frame

| Type | Text box | Font size RU / EN | Name field |
| --- | --- | --- | --- |
| TALK 000 | 2200 × 390 | 90 / 80 | 850 at size 70 |
| TALK 001 | 2180 × 450 | 90 / 80 | 850 at size 70 |
| WIPE_TALK | 910 × 135 | 50 / 50 | 494 at size 36 |

The TALK selector changes the preview calculation. It leaves the script's window type unchanged. Short skit `#20103` uses WIPE_TALK dimensions regardless of the selected frame. For `CINEMA_SUBTITLES`, the dialogue frame provides an estimate. Check subtitle placement in the actual video separately.

## Issues and warnings

- **Issues** includes missing pairs, empty dialogue, invalid control characters, missing or added markers and changes in their order. `LEN` may concern text width, row count or the speaker name.
- **Review** shows warnings. **Outside Standard** lists characters missing from the metrics table. If the font is unavailable, the check uses estimates. In-game substitutions can be wider than their labels. The issue and warning counts can include the same pair.
- The check accounts for explicit line breaks and `<br>`. Check trailing spaces, control tags, variables and placeholders. If the line is too wide, shorten the phrase first. Adding a line break changes the marker sequence and may take the text beyond the available height.
- **No match** indicates that no counterpart was found in the other language. Voiced lines pair by command and voice ID in occurrence order. Unvoiced ones pair by command and source position. After adding a pause, displayed row numbers can differ between languages.

The panel draws an approximate frame using Standard metrics. It does not substitute values from a particular save. If another window has changed the source script, keep a separate copy of your text, reopen the scene and run the check again.
