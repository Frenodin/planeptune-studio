# New skills, status effects and EXE Drive

**Record editor** can link three new rows in one project. First make a shorter version of Poison. Then give Uni a move with that status and a separate copy of her EXE Drive. The original skills stay in the game.

## Prepare a custom status

1. Open **Record editor** → **Status effects**. Find Poison #11 with power −1, duration 2,400 frames and interval 120 frames.
2. Click **Create copy**. Pick a free ID from 31–999, for example `188`, and name it “Short Poison”.
3. Keep power `-1` and interval `120`. Reduce duration to `1200`. Click **Save** and look up the copy by ID.

The status retains its prototype’s type. Power can range from −99,999 to 99,999. Duration and interval accept 0–999,999 frames. If duration is nonzero, the interval cannot exceed it. The time fields use frames, so convert any timings you have in seconds first.

## Create Frost Shot

1. In the same window, choose **Skills and EXE** and find #6043 Venom Shot. Click **Create copy** and choose a free number from 15000–19999, for example `16561`.
2. Name the copy “Frost Shot” and describe the effect. Set **Hero for copy** to Uni #6 and **Learn at level** to `22`. The level must exist in the chosen hero’s progression.
3. Keep #6043 with action `30601_ATK_SpSkill03` under **Animation and direction**. In **Status 1**, choose your new #188 in place of #11. Keep the prototype’s attack parameters to isolate the duration change.
4. Click **Save** and check the new row. The original retains level 31 and Poison #11. The copy has level 22 and status #188.

The direction list is filtered by move type. The selected row supplies the action name, target effect, normal and HDD sequence IDs and icon. The recipient must already have a move with the same type and action. For a **Hero has no such animation** error, select a sequence from that hero’s own set. Renaming a move does not create a new animation or visual effect.

## Add Polar Flare EXE

1. Find Uni’s Brave Burst #6051. It is an EXE Drive with action `50000_ATK_ExDrive`, power 120 and four hits.
2. Make a copy with a free ID, for example `16562`. Enter the name, description, hero #6 and unlock level `15`. Keep sequence #6051.
3. To adjust damage, change only **Skill power** and note the original value for comparison. Check target range, hit count and statuses. Click **Save**.

Changing the owner in this editor requires a copy. To assign one existing skill to multiple heroes without a new ID, use [Learning](hero-skills.md). The test on the standard card reads its own skill project.

## Export linked changes

Check **Modified** separately under **Status effects** and **Skills and EXE**. Click **Export tables** once for the project. The output contains updated game tables, text and, for these copies, a `BepInEx/plugins/StudioSkillAssignments` folder with the adapter and `assignments.json`. Expect bindings from #16561 to #6043 and #16562 to #6051. Keep the folder structure intact.

To remove the custom poison, first set Frost Shot’s first slot back to #11 and save, or reset the move copy itself. Then reset #188. Before rolling back a mod that added skills already learned, prepare a save from before those unlocks.
