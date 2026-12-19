# Find a broken quest chain

When a quest fails to appear, check whether the player can satisfy its prerequisites. **Quest chains** reads saved records, shows mandatory links and separates the root problem from branches that depend on it. No game launch is needed.

## Open the check

Click **Check quest chains…** on the [card](story-quests.md). The list opens on the selected quest. A second entry point is **Mod project → Quest chains…** for the selected project. To edit from the results, open that project in the editor. If a different project is active, **Open record** may be unavailable.

Enter an ID with or without `#` or part of the title. Check the source, status, conditions and **Path to condition** on the right. Read the path from the selected entry towards its prerequisite. **Related records** buttons clear the filter and jump to a linked quest. **Open record** takes you to the original quest card or the [custom story](story-custom.md) editor.

## Walk through 1040 → 1030 → 1020

Quest `#1040` triggers on completion of `#1030`. In turn, `#1030` triggers on completion of `#1020`. The latter needs `#1010` first. Follow the related records to find that sequence.

To see the difference between a cycle and a blocked branch, make a separate practice copy with no prior edits to `#1020`. Save this exercise only in that copy.

1. In the [conditions](story-conditions.md) for `#1020`, choose **Start requirement 1**. Keep **Quest completed**, `=` and value `1`. Change the target from `1010` to `1030`. Click **Save changes**.
2. Run the check, choose **Mandatory cycles** and find `1020`. Expect `#1020 → #1030 → #1020`. Neither quest can come first.
3. Open **Unreachable branches** and find `1040`. Expect `#1040 → #1030 → #1020 → #1030`. Quest `#1040` itself lies outside the loop. The earlier prerequisite needs correction.
4. Restore target `1010` in the first row of `#1020`, save and click **Check again**. Verify all three IDs. Keep the practice loop out of your release.

## Interpret the results

| Filter or status | Action |
| --- | --- |
| All records | Start here for an ID search. The first pair of summary numbers shows matches and total records. Error, warning and repeat counts cover the entire project. |
| Errors and warnings | Work through causes first, then dependent branches. **Conditions and references** excludes cycles and blocked branches. |
| Missing prerequisite | A mandatory reference points to a missing quest or the wrong record type. Check the condition type and ID. |
| Invalid record | Compare the source table, project and values in the condition group. |
| Impossible requirement | Requirements contradict each other. For instance, the same event on `#20103` would need both 1 and 0. A condition can also forbid completion of an indirect prerequisite. |
| Check reference | A record is missing but the comparison allows zero. Check the intent behind the reference. |
| Repeatable | The `possible_count_` field differs from 1. The entry shows its actual value. The check covers the first activation. |
| Custom quests | Storyboard records from `.svsdata.json`. The specified prerequisite is included in the chain. |

Unmodified tables on build `11797782` yielded 497 records, one warning and one repeatable quest. Request `#2041001` references missing record `#2041002` in its availability end condition. Quest `#9001` has `possible_count_ = 0`. Compare with the original state before attributing a finding to your edit.

The check covers mandatory conditions and triggers on earlier quest completion. A request's availability end condition must be false at the start. Ending on its own completion is therefore valid. Scripts, map access, trigger placement and the state of a particular save require separate checks. **No known blocker** is limited to this scope.
