# Saving, drafts and project history

Recovery depends on whether you saved a document. While typing a number you can undo within the field. Saving changes the project document. If an editor closes before a save, some tools keep a separate draft.

## Save a change and check history

1. Open [Northern Patrol](project-start.md). In **Record editor**, select item #603106. Change its buy price from `880` to `920`.
2. Click **Save**, or use `Ctrl+S` with the default shortcuts. Wait for the result message. Reopen the record to check the value.
3. Open **Mod project** → **History**. New entries appear first, with timestamps in UTC. Look for `Δ Records.svsdata.json`.
4. Click **Undo · Ctrl+Z** and return to the editor. The price is 880 again. To restore 920, open **History** and click **Redo · Ctrl+Y** before saving another change.

| Indicator | Meaning |
| --- | --- |
| `+`, `−`, `Δ` | A document was added, removed or changed |
| `●` and `○` | Applied steps and steps available for redo |
| Position, for example `3 / 4` | Three of four history entries are currently applied |

Undo restores the entire saved document. When an operation changes multiple files, one undo can move the position by several rows. This applies to [ID changes](project-ids.md), [table import](project-tables.md), asset recovery and related world files. Saving a new change after undo replaces the redo branch. Take a [named version](project-versions.md) before experimenting.

Text fields, map tools and the weight brush handle their own undo commands first. If prompted to close child windows, save anything you need before agreeing. For an intentional rollback of a saved change, use the buttons in **History**.

## Recover a draft

Studio writes working copies under `.drafts` in the current projects directory about 0.8 seconds after the last supported edit. Drafts stay out of builds. A sudden interruption can still lose the last keystrokes.

| Where you worked | How to continue |
| --- | --- |
| Record editor | Open the same category and source record. Before typing anything new, click **Recover draft**. For a copy, check the new ID as well. **Cancel editing** clears the draft. |
| Dialogue | Open the same scene without new edits and click **Recover draft**. Check the lines and command blocks, then save. |
| Look | Open the same look ID. Studio checks and restores a compatible draft automatically. Local undo returns to the saved appearance. |
| Encounter | Use **Open project…**. Look near the top of the list for `encounter-….svsproject.json` from `.drafts`. Check the roster and save the recovered data as a new document. |

For a record, Studio checks the source revision and field set. For dialogue it checks the source script and counts of lines and blocks. If the source changed, keep a separate copy of the draft and compare its values with the current record. Save manually at regular intervals in other editors.

## If history will not open

For **Refresh change history**, close the project window and open it again. Make sure a second window is not changing these files. If a grouped operation was interrupted, Studio checks the journal against the project description on reopening and restores a consistent state.

For an **External change** or checksum error, stop making manual edits. Copy the entire project folder, including `.history` and any `.studio-transaction.json` journal. Check the [event log](project-diagnostics.md). If an intact named version is available, create a separate copy from it. Document history leaves enabled packages and player saves untouched.
