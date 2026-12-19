# Insert a pause and edit scene commands

Commands are attached to the next dialogue line, subtitle or scene ending. Add 0.8 seconds before Nepgear's second line in scene `10020` and verify that the same voice stays with the line.

## Add two rows

1. Open [Nepgear's line](story-dialogue.md) with voice `000010020050001`. Click **Edit preceding commands**. On **Scene script**, check the **Commands before** list for original row 22 and the correct text.
2. Inspect the end of the block first. The original creates and places character `500` here. The button appends the pause **at the end of the selected block**, independent of the caret position.
3. In **Pause (s)**, enter `0.8` or `0,8` and click **Add pause** once. The duration field accepts a finite nonnegative number.
4. For the English file, two rows should appear at the end of the block.

```text
eWAIT_TIME;0.8;
eRUN;
```

The Russian version of the same scene uses a different delimiter.

```text
eWAIT_TIME,0.8,
eRUN,
```

Click **Save changes**. In **Saved script**, find both commands on rows 22 and 23. The following `eTALK_SET_ALL` is now on row 24. Reopen the scene, verify the voice and click [**▶ Play saved**](story-player.md). For matching timing in both languages, save the pause in each resource separately.

## How blocks work

The first command in the resource must be `eSTART`. Block boundaries are `eTALK_SET_ALL`, `CINEMA_SUBTITLES` and `eEND`. You edit the interval **before** the selected boundary. Keep the boundary itself out of the command field. To change actions after the last line, choose **End of scene**. Short `WIPE_TALK` resources may have this tab disabled.

The source boundary number preserves the text reference even when you add several rows above it. The full script view updates after saving to the project. **Restore original commands** restores the selected block only from the game. Click **Save changes** and check the boundary position again. Text and other block edits are saved together.

## Command validation reference

On build `11797782` the editor recognises 76 commands in changed rows. The table shows the accepted number of arguments **after** the command name. Slash-separated alternatives are exact counts. For example, `eCHARA_SET_POSE` accepts two or five arguments.

| Arguments | Commands |
| --- | --- |
| 0 | `eRUN`, `eTALK_CLOSE`, `eTALK_RESET_NAME`, `eUI_SELECT_OPEN`, `eWAIT_WORK`, `CINEMA_READY` |
| 1 | `eFADE_END`, `eFADE_START`, `ePARAM_SCENE_TIME_ZONE`, `ePARAM_SCREEN_MODE`, `eROUTE_JUMP`, `eROUTE_LABEL`, `eEFFECT_END`, `eSHAKE_STOP`, `eSOUND_BGM_PLAY`, `eSOUND_BGM_STOP`, `eTALK_SETUP`, `eTALK_SET_FACE`, `eTALK_SET_NAME`, `eTALK_SET_TEXT`, `eUI_SELECT_SETUP`, `eWAIT_TIME`, `CINEMA_PLAY`, `DATABASE_SET_WORLD_MAP_TYPE`, `DATABASE_UNLOCK_GALLERY_BGM`, `ENDING`, `UI_HELP` |
| 2 | `eBG_DELETE`, `eCHARA_SET_EXPR`, `eEFFECT_DELETE`, `eEFFECT_PLAY`, `eSTILL_DELETE`, `eSTILL_READY`, `DATABASE_ADD_GLOBAL_INT`, `DATABASE_DUNGEON_CLOSE`, `DATABASE_DUNGEON_OPEN`, `DATABASE_GLOBAL_INT_SET`, `DATABASE_PARTY_OUT`, `DATABASE_SET_CHARA_VOICE_OFF`, `DATABASE_SET_PARTY_PARTNER` |
| 3 | `eCHARA_SET_ALPHA`, `DATABASE_ITEM_ADD`, `DATABASE_PARTY_IN`, `DATABASE_SET_CHARA_INFO`, `DATABASE_SET_RESEARCHER`, `DATABASE_SYSTEM_FLAG_SET` |
| 4 | `eBG_CHANGE`, `eBG_SET_SCALE`, `eCHARA_SET_OFFSET`, `eCHARA_SET_SCALE`, `eSTILL_SET_SCALE` |
| 5 | `eBG_SET_POS`, `eEFFECT_SET_POS`, `eSHAKE_ALL`, `eSHAKE_ALL_Y`, `eSOUND_SE_PLAY`, `eSTILL_SET_POS` |
| 6 | `eSHAKE_BG`, `eSHAKE_CHARA`, `eSHAKE_CHARA_Y`, `eSOUND_SE_STOP` |
| 7 | `eCHARA_CREATE`, `eEFFECT_CREATE` |
| 1 / 2 | `eCHARA_SET_ORDER` |
| 1 / 6 | `eSHAKE_CHARA_X` |
| 2 / 3 | `eCHARA_ANIMATION`, `eCHARA_DELETE`, `eTALK_SET_VOICE` |
| 2 / 5 | `eCHARA_SET_POSE` |
| 2 / 6 | `eUI_SELECT_SET_ANSWER` |
| 3 / 4 | `eBG_CREATE`, `eSTILL_CREATE` |
| 3 / 4 / 5 | `eCHARA_ADD_POS` |
| 4 / 6 | `eFADE_SETUP` |
| 5 / 6 | `eCHARA_SET_POS` |
| 7 / 8 | `eCHARA_SET_IN_POS` |

### Syntax and errors

- Use one command per row. Check the delimiter hint in the current window. Trailing delimiters are stripped when counting arguments. An empty row inside a new block is not a pause.
- In the command text, use a decimal point without extra spaces. Numeric `DATABASE_*` arguments must be integers. Commands are case-sensitive. Avoid tabs and hidden control characters.
- Text is accepted in argument 1 of `eTALK_SET_NAME`, `eTALK_SET_TEXT`, `eFADE_SETUP` and `DATABASE_DUNGEON_OPEN`, in argument 2 of `eEFFECT_PLAY` and `eCHARA_SET_EXPR` and in argument 5 of `eSOUND_SE_PLAY` and `eSOUND_SE_STOP`. For `eUI_SELECT_SET_ANSWER`, text arguments are 2 through 6. Keep the current delimiter out of these values.
- If an error identifies a **Block line**, count from the first row in the selected block. Unchanged original records are copied as they are. Inserted and replaced rows are validated after editing.
- Syntax checks do not establish that every target exists or every effect is visible. After saving, check the [playback trace](story-player.md), especially for [camera, models and effects](story-stage.md). Export from the [main scene panel](story-dialogue.md).

To add new lines with choices, use the [custom scene storyboard](story-board.md). An existing scene's editable blocks preserve the original dialogue structure.
