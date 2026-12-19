# Profile snapshots and comparisons

A snapshot is a named state of one library profile. It pins exact package versions, ordering, disabled entries, settings and conflict decisions. Use it to compare two setups before deploying anything.

## Capture a baseline

1. Open **Mods** and select a profile. This example uses `Armory` with the [buy price set to 640](conflicts.md).
2. Choose **Snapshots…**, enter `Shelf A` and click **Save current profile**. You can keep the proposed date and time instead. Names must be unique within the profile.
3. Check that the name appears in the list. The byte count after saving is the added library metadata. The snapshot references packages already in storage.

## Compare two states

Return to **Mods**, swap the two price edits and select 690 under Conflicts. Open snapshots again. Select **Current profile** on the left and `Shelf A` on the right, then click **Compare**.

Our comparison showed changes to the positions, ordering mode, selected provider and price. On the `DbItem/200602/money_buy_` row, the current result is **690** and the snapshot has **640**. Check **Include unchanged rows** to confirm the adapter version stayed the same.

To compare two saved setups, select a snapshot on each side. You can do this without restoring either one. Save the new setup as `Shelf B` if you want to keep it.

## Restore a setup

1. Select **Current profile** on the left and your snapshot on the right. Run the comparison again.
2. Save your current experiment to a separate snapshot if you might need it.
3. Click **Restore profile** and confirm the replacement. Verify the profile and repeat the comparison against the same snapshot. The price should be back at 640.
4. Changing the installed stand requires a separate [deployment plan](deployment.md). Player saves have their [own restore process](profiles-data.md).

If a version is missing, check the ID, version and SHA-256. Recover the exact package from your backup. A similarly named archive may contain different data.

## Remove or share

**Delete snapshot** releases its references. While the snapshot exists, [cleanup](storage.md) keeps the referenced versions. Deleting a snapshot and cleaning unused packages are separate operations. **Share mod lists…** creates a [list for comparison](transfer.md) you can send without the mod files.
