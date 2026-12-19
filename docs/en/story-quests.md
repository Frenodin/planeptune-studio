# From a quest card to the right scene

Open **Quests** in the catalog and find `#1020`. In **Chapter01: rPhone**, the quest number ends in 020 and the scene number is `10020`. This pair illustrates how to distinguish a quest, a filename, a script row and a voice cue.

## Four sources

On Steam build `11797782` the catalog reads 497 original records. Each category has its own way to start and finish.

| Table | Records | Example | What to inspect |
| --- | --- | --- | --- |
| `DbQuestMain` | 302 | `#1020` | Main quest, prerequisite, map entrance and full scene |
| `DbQuestSub` | 43 | `#41010` Assistant Functions | Side quest, availability between events, locator and scene |
| `DbQuestSkit` | 105 | `#20103` Chapter01: The Trendfluencers | Skit tied to an area on the map |
| `DbTweetOrder` | 47 | `#2030001` E.V.P. | Request with an objective, availability window and item rewards |

For a separate story, see [creating a quest](story-custom.md). To find a quest from [Map objects](world-map.md), select an event and follow its quest card link when present.

## Read card #1020

1. Check **Game ID**, **Source file** and **Scene**. The additional IDs menu lets you copy the title ID and scene ID separately.
2. Under **Start conditions**, find completion of quest `#1010` and entry to **Used Game Shop Ruins** `#401001` via entrance `1`. The first is a progress check. The second is the expected trigger.
3. Under **Completion conditions**, check scene `#10020`. Other records may list a follow-up action below, such as a map transfer, return to base, battle, ending or variable assignment.
4. Wait for **Linked scene** to load. This example uses `scenario_00010020.csv` with 37 dialogue lines. The card also refreshes **Reward**. This scene lists no items or gallery music.
5. Click **Open scene**. Nepgear speaks the second line. It is source row `22` with voice ID `000010020050001`. Preserve the leading zeros when looking up the cue.

You can now [replace the line](story-dialogue.md), [insert a pause](story-commands.md) or [preview the scene](story-player.md). To change when the quest starts, go back to [conditions](story-conditions.md) first.

## Compare a skit and a request

Quest `#20103` has two simultaneous conditions. Quest `1140` must be complete and `1170` must still be incomplete. The event uses map `103001` and locator `1`. Its [3D trigger area](world-triggers.md) determines where it fires. The file `talk_01010030.csv` has four lines and no editable command blocks. This is a normal case for a short conversation.

For `#2030001`, the card shows the objective of defeating 10 Pixelvaders, availability ending on completion and a [reward](story-rewards.md). The request works without a scene. To see the prerequisite, open [quest chains](story-chains.md) and follow the link to `#2170`.

## If the scene button is missing

- **No scene assigned.** The event ID is zero or this is a request without a separate file. For example, `#3141` and `#3142` both have scene ID zero. Their next actions start battles `#3033` and `#3032` respectively.
- **The scene file is missing from this build.** An ID is present, but no matching file was found for the current catalog language. Quest `#31203` lacks file `#2120030` in both languages of the original build. For other cases, check the ID and game path. Custom project scenes are supplied by a separate module in the build.
- **Retry** is available after a load error. Check that the asset is accessible and the card references the correct scene. Once it loads, click **Open scene** again.

Use the raw data field to inspect the full set of quest parameters. Editable fields have dedicated panels. Save the changes in each panel before checking dependencies.
