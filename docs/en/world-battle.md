# Spawn checks, full battles and load tests

For project, form and export checks, use **Save project** and **Build package**. Open **Battle test** when you need evidence from the game client. Choose the question you need to answer first. Launch commands use a separate game installation.

## Choose a mode

| Goal | Action | Where the test stops |
| --- | --- | --- |
| Check spawns, models and initial facing | **Check spawns** | Once enemies appear after a single battle entry |
| Check a story dependency | The same button for a custom encounter with a condition | When the enemies are registered or the encounter is confirmed locked |
| Confirm a hit, victory and rewards | **Test damage and rewards** for battle `1021` | After a modded battle and a control battle following rollback |
| Compare frame times for different groups | **Load test · separate encounter** | After 60 frames in a dedicated scene |
| Read an earlier measurement without launching | **Previous runs** | Once the reports have loaded |

## Prepare the test client

Under **Settings → Folders**, check the game folder and **Shared editor stand**. Click **Prepare…** beside the path. You can verify an existing client again. For a new one, select a separate empty directory. When Studio asks for a save, select a manual `SAVE*.sav` from `SAVELIST` made during free exploration.

Check the source file, destination and copy size. The system save and local autosave are copied with the slot. Apply settings and reopen the editor. Battle testing requires the SDK, a prepared shared client for build `11797782` and a test save.

If using a library slot, check the deployed profile. If the editor reports a mismatch, roll back that profile's deployment in the library. Leave active slot files in place. Two simultaneous runs are blocked.

## Check Lookout's spawn

1. In the [encounter list](world-encounter.md), choose battle `1031` on map `103002`. For a routine check, keep one clone of Dogoo `#110`, level 1, 288 HP. If testing a specific hero, keep them in the roster. In a document with several battles only the selected encounter is tested.
2. Check Lookout's `X = 3`, `Z = 4` and angle `45°`. Finish entering values. **Check spawns** saves the project first, builds a test package and launches the client. Wait for automatic exit and rollback verification.
3. Check the name, clone ID and coordinates under **Test result**. A regular check captures a screenshot and compares models. The world position should be near `−79.29 · 12 · 57.35`. Tolerances are below 0.005 m for local X and Z, below 0.02 m for world X and Z, and below 0.6° for specified facing.
4. Click **Open folder**. In `result.json`, check `mode = placement`, the `mod.copies` list and the rollback result. This completes the placement check.

For this single-Dogoo test the stand keeps only the clone under test in combat. With other rosters on a stock arena, weak Dogoos temporarily stand in for the original enemies. This explains the absence of Guardian Angel `#5050` in the screenshot. The normal encounter package keeps the stock enemy.

### Conditional encounter

Choose Sentry's custom encounter on map `103001` with **After the event is completed** for `#1020`. The test checks the selected save's progress and brings the party to the centre. In the `mode = condition` report, inspect `mod.condition.count` and `available`. A zero count hides the marker and prevents entry. A positive count should allow the enemies to spawn. This mode may omit the screenshot.

To verify the opposite branch on the same save, preserve the original condition and select **Before the event is completed** in a project copy. Run again only if you need that dependency check.

## Full battle test

**Test damage and rewards** is available for stock battle `1021` on map `103001` at locator `24`. Use it when testing combat itself. The button is hidden for other encounters.

In the first battle the stand checks models, starting stats, AI, target selection, a hit with an enabled attack and HP changes. After victory it checks awarded experience, credits, Disc Coins and items. It then removes the package and runs a control battle with the stock roster from the same save. The result shows the skill, target ID, HP before and after the hit, and enemies after rollback. Compare `mod` and `control` in the `mode = full` report.

This test has a limitation. It reads base project fields when comparing stats and rewards, while the package may contain the results of [difficulty and reward adjustments](world-balance.md). If a check fails on those numbers, compare them to the preview. For a separate baseline test, use a project copy with difficulty off and rewards at 100%.

## Load test

This independent measurement runs on map `102001` in battle `1011` by the river. You can use it without an open project. The dedicated scene uses Dogoo `#110` with 288 HP. Project roster and export settings stay unchanged. Prepare a stand without additional mods.

1. First click **Previous runs** and select an entry. The list includes completed checks for the current build and `GameAssembly.dll` version with verified rollback and measurement files.
2. For a new measurement, choose 1, 6, 12 or 30 actors and click **Launch game · 60 frames**. The stock encounter has six slots. Groups of 12 and 30 are stand-only.
3. Compare **Models** with **In view**. A loaded model can be outside the camera view. A maximum deviation above 0.05 m calls for a position check. A confirmed measurement requires all models ready, visible and within tolerance.
4. Compare the median, P95 and maximum frame time in milliseconds. For 60 frames, P95 here is the 57th value in ascending order. Higher values mean a frame took longer. The result applies to this scene and build. It does not establish a maximum group size.
5. Click **Open report folder**. Check `mod/formation.png`, `mod/frames-ms.txt`, `result.json` and `restore.json`. Record the test conditions when comparing system settings.

## If a run stops early

For a disabled button, check the fields, stand path and whether you reopened the editor after setup. After an error, open the folder in the message. Keep `error.txt`, `plan.json`, `apply.json`, `rollback.json`, `mod/quest-events.tsv`, `mod/Unity.log` and `mod/BepInEx.log` if present for diagnosis. If the editor reports a mismatch after rollback, check stand deployment status first. A missing result cannot confirm that the previous state was restored.
