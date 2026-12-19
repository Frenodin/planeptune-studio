# Guided lessons

Studio has a short greeting wizard and a separate course with seven lessons. For a finished file, choose [Build your first mod](first-mod.md). To practice working with the tools, open **First steps**.

## Complete a lesson

1. Select **First steps** in the manager or press **F1** in the editor and select the course. Wait for the catalog to load.
2. Choose a topic. Read the current task on the right, check the diagram and hint, then click **Start lesson**.
3. Perform the action using the record named in the window. **Open lab** opens a separate exercise with its own checks. Wait for a check mark before advancing.
4. If a step does not register, check the category, name, ID and active tab. For map placement, pick a point on the floor inside the circle and away from its center. For dialogue, check the speaker and row number.

## What the course checks

| Lesson in Studio | What to look for | Independent wiki exercise |
| --- | --- | --- |
| Search and tabs | Selecting a result versus pinning its record | [Uni and Rom in separate tabs](collections.md) |
| From quest to dialogue | How a quest links to a scene and a pair of translated lines | [Scene #10020](story-quests.md) |
| Neptune’s first mod | Eight actions in a training copy including a build and rollback | [Training copy](project-practice.md) |
| Dogoo in 3D | A valid point on a walkable surface | [Lookout on #103002](world-encounter.md) |
| A pause before dialogue | The position of a command relative to the selected line | [Scene commands](story-commands.md) |
| A Re;Birth2 outfit | Selecting a source and texture folder. Requires local Re;Birth2 files | [Comparing sets](import-sets.md) |
| Your first Lua handler | Two local events and their log entries | [An enemy spawns](script-start.md) |

Built-in tasks have fixed completion criteria. Use the values shown in the lesson window to pass them. The last column lists independent exercises.

## Continue or start over

Progress is stored locally in `first-steps-v1.json` next to preferences. **Continue** resumes at the saved step. **Restart** clears the checks for the current unfinished lesson. **Repeat** restarts a completed lesson.

Repeating the training project creates a separate folder. Older attempts stay on disk. Compare their paths against your [working project locations](workflow.md) before reclaiming space. Closing a lesson leaves your sources intact.

## Use the lesson panel

In **F1**, search help by title or body text. **Your shortcuts** shows current assignments. In a lesson, click **Go to** to open the relevant screen, or **Hint** for help. For an ID search step, type the exact number with or without a hash, select the required category and highlight the matching entry. Extra words prevent the check from passing.

**Check** verifies the action. **Back** revisits a step. **Skip** moves forward without marking it complete. At the end the course returns to the first incomplete step. Choose **Finish** to close a completed course. **All lessons** returns to the topic list.
