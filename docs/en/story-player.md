# Play a scene and inspect command coverage

Preview lets you follow a branch, hear dialogue and see which rows Studio executed, skipped or could not display. It uses the saved script. Unsaved text can be checked separately in [Layout](story-layout.md).

## Walk through the opening

1. Open scene `#10020` from [quest #1020](story-quests.md). If you inserted a [pause before Nepgear](story-commands.md), click **Save changes** first.
2. Click **▶ Play saved**. The status shows the scene ID, current dialogue number, total dialogue count and the line's script position. Hover over the status if a long message is clipped.
3. After the first line, click **Next** or press Space or Enter. Wait for the pause and Nepgear's line. Advancing stops the previous voice. **Audio** controls both voice and background music. Turning it off stops both channels. After re-enabling it, subsequent commands can start audio again.
4. To check only the opening, click **Back** or press Esc. **Command coverage** opens. For a full route, wait for **Scene complete** and click **Close**.

The counter compares dialogue you have visited with all lines in the file. A branch can take you elsewhere, so completing a route does not require reading every line.

## Compare two paths in an existing script

Find **Chapter05: Free Time #5030** in the catalog. Open scene `#50030`. In the original version row 99 starts a choice, rows 100–102 define three answers and row 103 opens the menu.

- When the options appear, choose the museum. **Next** stays disabled while choices are open. Answer `2` targets the label on row 113. Execution continues after the label and reaches a jump to label `4` on row 117.
- Return to the trace. Verify that row 117 has a visit and row 123 in the third branch has none.
- To compare paths, record that result before playing again. Choose the third answer on the second run. Now the section after label `3` on row 119 executes, including Nepgear's line on row 123.

Each `eROUTE_LABEL` number must identify one destination. An `eROUTE_JUMP` resumes execution after that label. A label can therefore have zero visits even when its branch runs. Check rows inside the branch. For new choices, use the [storyboard](story-board.md).

## Read the coverage report

| Filter | What it shows |
| --- | --- |
| All commands | Nonempty commands in the merged saved script. The `command` header is excluded. |
| Executed | A handler processed the command. Repeat visits increment its counter. |
| Skipped | A row outside the route, playback stopped before reaching it, or no separate preview action. Select it to see the reason. |
| Unsupported | No handler or a required asset was unavailable. For example, `eCHARA_SET_EXPR` facial expressions are not simulated in this version. |
| Error | An error stopped playback. Check the command number, message, references and arguments. |

In the pause exercise, row 22 should contain `eWAIT_TIME` and row 23 `eRUN`. The latter can appear as **Skipped** with an explanation about an engine command. The same applies to `eWAIT_WORK` and `eFADE_SETUP`. Keep them in the game script when needed.

**Go to line** and double-click select a row in the saved script. **Go to editor** opens the corresponding dialogue line or a row in an unchanged block. If the block already has new edits, save and replay first.

The report covers the last preview in this window. A change to the saved script clears it. **Partial simulation** can appear even after reaching the end of a route if any visited commands were unsupported or skipped. Loop protection stops playback after the greater of 4096 steps and 12 times the script length.

## Variables and events in preview

In a standalone preview each run starts with empty simulation state. If triggered from [section Play Mode](world-play.md), variables and awarded items can persist across actions in that run. Simulation changes do not write to the game save.

| Commands | Player behaviour |
| --- | --- |
| `DATABASE_GLOBAL_INT_SET`, `DATABASE_ADD_GLOBAL_INT` | Assign an integer or add to the current value. The first addition starts from 0. |
| `DATABASE_SYSTEM_FLAG_SET` | Set a flag using two numeric keys and a value. |
| `DATABASE_PARTY_IN`, `DATABASE_PARTY_OUT`, `DATABASE_SET_PARTY_PARTNER` | Update party membership and partner links. Removing a hero clears their links. |
| `DATABASE_DUNGEON_OPEN`, `DATABASE_DUNGEON_CLOSE` | Mark a location as open or closed in local state for a numeric ID. |
| `DATABASE_SET_CHARA_VOICE_OFF` | Mute or unmute a character. ID `-1` sets the global rule and clears earlier exceptions. |
| `DATABASE_UNLOCK_GALLERY_BGM`, `DATABASE_SET_WORLD_MAP_TYPE` | Track gallery music and world map type. |
| `ePARAM_SCENE_TIME_ZONE`, `ePARAM_SCREEN_MODE` | Track the scene time zone and screen mode. |
| `DATABASE_ITEM_ADD` | Display a reward and wait for input. Play Mode also updates the simulated inventory. |

In the original scene `80240` for quest `8240`, rows 121 and 122 first mute everyone and then allow hero `#5` to speak. If only Nepgear is audible, check these commands before replacing sound files. At the end, inspect the simulated changes and [visual command support](story-stage.md).
