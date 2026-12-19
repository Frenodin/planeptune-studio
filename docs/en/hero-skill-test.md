# Test an assigned move in battle

**Test in battle** launches a separate test copy of the game. Use it when you need to confirm that the move executes. For this example, use [Venom Shot #6043 assigned to Ram #8](hero-skills.md).

## Prepare the test

1. Save your changes through **Assign to hero** → **Learning**. Ram at level 18 should appear on the #6043 card. The original owner, Uni #6, can remain in the list.
2. Check that the test stand is ready and no other game test is running. To check only saving or export, simply reopen the card and verify the values.
3. Click **Test in battle**. In **Battle skill test**, select Ram #8 explicitly. Another owner may be selected by default.
4. Set **Level** to `18`. This assignment allows levels 18–99. Check the opponent, Dogoo #110 at level 1 with 288 HP. The test uses exactly one such enemy.

## Run one trial

Click **Start test**. The editor takes the saved skill project, temporarily prepares the required files on the test stand and uses an isolated save slot. Wait for the test to finish. Hero selection and closing the window are disabled during the run.

The test checks learning, battle equipment, command, selection of the right skill and the first application. For attack #6043, look for **Hit confirmed**, target #110 and an HP decrease from 288. The exact damage is unknown in advance. For healing, revival and statuses, check **Effect confirmed**, the recipient and the result.

This checks the first application. It cannot establish poison duration, total damage across an EXE’s hits, victory or rewards. No additional battle is required to complete the test.

## Read the report

Click **Open folder** before changing hero or level. Changing either field clears the previous result from the screen. Find `result.json` in the run folder. Check `hero`, `skill`, `unlock`, `level`, `target`, `hpBefore` and `hpAfter`. For this example, expect hero `8`, skill `6043` and unlock `1060438`. The report also links to the event log and, when available, a screenshot of the first application.

In a successful report, `restored` and `playerSavesMatch` should be `true`. The temporary test files were restored and the monitored save checksums matched. Your skill project edits remain in place. To revert them, [restore the original values and save](hero-skills.md).

## If the test fails to start or confirm the move

- Ram is missing from the list — check the saved assignment on the card. Copies from `Records.svsdata.json` do not appear here automatically.
- The start button is disabled — check the stand hint and level range. The lowest valid test level equals the unlock level.
- The game did not confirm the sequence — open the directory shown in the error and find the last `assigned.` event in `quest-events.tsv`. Check the owner, action and target type.
- The stand database differs or a previous trial is incomplete — recover the previous run or restore the original stand state before retrying. Keep the error log. Avoid replacing files manually during a run.
