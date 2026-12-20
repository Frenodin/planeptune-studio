# Training copy and rollback check

The built-in **Neptune’s first mod** lesson walks through saving, exporting and disabling a mod in a separate training library. Studio fixes the character and values for this exercise. To use your own data, start with [Northern Patrol](project-start.md).

> These edits stay in the training copy. To make a .svsmod file, [start with an empty project and change one price](make-mod.md).

## Open the exercise

1. In Help, choose **First steps** → **Neptune’s first mod** → **Start lesson**. For a lesson in progress, choose **Continue**.
2. In **Heroes**, type Neptune’s full name, select her card and click **Check** on the lesson panel. Replace the query with `#1` and confirm the second step. Both searches should return the same record.
3. Click **Training copy**. This exercise needs the original Neptune #1 record from build 11797782 with STR 17. The window shows the original value on the left and the training copy on the right.

## Complete eight actions

| Button | Expected result |
| --- | --- |
| 1. Edit STR | Enter the final value `22` on the right. The lesson requires an increase of exactly 5. |
| 2. Compare | Only strength changed, by +5. |
| 3. Undo | Both columns return to 17. The edit stays in the history. |
| 4. Redo | The training copy returns to 22. |
| 5. Save project | **Lesson folder** contains `Neptune.svsfield.json` with the original and new values of `param_.str_`. |
| 6. Export .svsmod | `Export` contains `local.svs.studio.fields-1.1.0.svsmod` and `local.svs.training.neptune-1.0.0.svsmod`. The first applies field changes, the second contains the edit. |
| 7. Enable | Two packages are active in the `First steps` training profile. Studio verifies the effective STR of 22. |
| 8. Roll back | Active packages return to 0. The project and export stay in the lesson folder. |

Click **Finish** to register completion in the editor. The exercise leaves the active project, regular profile and game installation untouched. You can complete it without importing the training packages into your main profile.

## Resume after a break

Close the window between steps. To return to the same attempt, continue the lesson and click **Training copy**. Studio reads `steps.json` and checks the results saved so far. **Repeat** in the lesson list creates a new attempt in a separate folder. **Redo** inside the exercise restores the edit you just undid.

If Studio says the step changed, reopen the lesson. For an original STR mismatch, check the game build and table. If the training project files, packages or profile contents differ, keep the old folder for diagnosis and start a fresh attempt. Editing progress manually cannot replace verification.
