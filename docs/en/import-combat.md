# Combat moves, effects and character growth

The importer assigns clips to SvS animation events. SvS handles hits, targets, damage and the rest of the skill logic. Use **Use in combat** for one clip or **Move set…** for multiple attacks and forms. Decide whether to import progression first.

## Import stats, growth and skills

The checkbox appears for these profiles after **Select character…**. Enabling it changes the owner of the action table. Changing the character or toggling the checkbox clears previously selected move sets.

| Source | Source IDs | What Studio checks |
|---|---|---|
| [Game Maker](import-game-maker.md) | `1–8` | Corresponding SvS prototype with the same ID, experience and stats across all 99 levels, skill type, unique match and combat parameters |
| [SvS on Switch](import-switch.md) | `1–8` | Owner, 99-level table, name, type and compatible skill parameters |
| [Unlimited](import-unlimited.md) | `1` and `11–17` | Mapping `1 → 1` and `11–17 → 2–8`, 99 levels and unlock levels for unique matches. Combat parameters come from SvS |

Expand **Skills and EXE** in the wizard. Matches show a level and an ID pair. Check **Skipped** for the reason. Possible causes include a different type, missing unlock, parameter mismatch or lack of a unique match. Unmatched Switch slots keep their default assignments. For Game Maker, also check rows marked **Not granted**.

### Why Uni differs between two games

Reading Game Maker’s tables for Uni `#6` produced 21 matches and four skips. For example, `#6010` maps to SvS `#6002` and unlocks at level one. Uni `#15` in the tested copy of Unlimited maps to the same SvS prototype, `#6`. All 99 levels were read, while 38 skill entries lacked unique matches. This can happen even with a valid growth table.

## Assign one combat motion

1. In Game Maker, select Uni `#6` and her base form. Enable **Import stats, growth and skills** to use her corresponding action table.
2. Select `30031_ATK_FirstPower_Start_C0600`. Click **▶ Preview** and inspect the wind-up.
3. Enable **Use in combat** and choose **30031 · Power**. **First attack** covers all three starting codes `30021`, `30031` and `30041`. Choose a specific code for a narrower assignment.
4. Start with **No effect**. To test a Game Maker particle cue, select a preset such as `EF_BT_CO_002_001` and set **Timing, %**. Valid values are integers from 0 to 99, with 35 as the default.
5. Preview again. The effect name button jumps to the calculated frame. When satisfied with the timing, click **To hero wizard**.

The list offers Rapid, Power, Break, ten Combo positions and three SP actions. Choosing another clip clears the single assignment. In this version the effect catalogue is limited to eligible `EF_BT_PL_*` and `EF_BT_CO_*` assets from Game Maker. The converter rebuilds supported particles without source game scripts.

## Configure several actions

1. Choose the character, progression option and form. Click **Move set…**. Verify the SvS owner ID in the title. Without progression import, it defaults to `#1`.
2. Check the skill ID and event code in each row. **Stats** appear in the order cost / power / break / hits. In Uni’s Game Maker example, `#6002` has `1 / 65 / 5 / 1`.
3. Click **Match event codes**. Automatic matching fills only empty, available rows with exactly one match. For `30031`, a candidate is the code itself or a name beginning with `30031_`. A name match alone cannot confirm a good pose. Preview the clip separately.
4. Choose other clips manually. **SvS default** keeps the original animation. Set a percentage for an available effect. The effect selector is disabled for EXE event `50000`.
5. Click **Done**. Switch to HDD and repeat the setup for that form. Each form keeps its own set. The button shows the number of selected assignments.
6. Click **To hero wizard** and read the report for each form. A move set or imported progression locks prototype selection because the assignments already depend on that prototype’s table.

For Uni #6 from Game Maker the test matched 14 of the 24 moves for the base form. On the second row, event `30031`, choose `EF_BT_CO_002_001` and keep the time at 35%. Click **Done** and look for `normal × 14` at the bottom of the window. The number counts assigned motions. Adding an effect to one of them leaves that count unchanged.

**Back** discards current dialog edits. **Reset → Done** removes assignments for the current form. While any set remains, the single **Use in combat** option is disabled. Clear the sets on all forms to restore it.

Field checks, preview and [export](import-heroes.md) verify different stages. To check a specific event in-game, trigger that action on the corresponding form separately.
