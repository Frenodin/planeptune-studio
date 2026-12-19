# Find a faulty mod

Start by identifying the mismatch. A library audit can detect a damaged archive. Automatic search can identify two edits to one field. If no conflicts appear but a configuration changes a particular file, use a guided check to narrow down the mod set.

## 1. Check the library before using the stand

Select a profile in **Mods**. The buttons above the table have different scopes. Keep the game closed.

| Button | Checks |
| --- | --- |
| **Verify profile** | Dependencies, conflict decisions and enabled archive contents for the current profile |
| **Audit library** | All registered archives, game build, SDK version, dependencies, order and decisions for each profile |

In the tutorial library containing `Armory`, `Lastation` and `default`, verifying Armory checked 3 packages. The library audit covered 6 archives and 3 profiles for SvS `11797782` and SDK 1. In a separate library with `Radio` and two greeting versions, the audit reported 5 archives and 3 profiles. A release shared by several profiles counts once.

If the audit fails, **Library audit** opens. Copy the text identifying the ID, version, hash or profile. For a damaged archive locate an exact copy. For a missing package review [dependencies](dependency.md). For an unresolved field open [conflicts](conflicts.md). Repeat the audit after correcting the issue. The selected profile may be sound while a different one still has an error.

### The profile passed verification but a destination conflict remains

In the `Radio` profile we selected **Installation target → Game folder · view only**. All four packages passed dependency and SHA-256 checks. Yet **Deployment plan** still showed `destination content conflict: BepInEx/plugins/SvsExtender/SvsExtender.dll`.

Both results are valid. The archives in the library are intact, while the selected folder already contains a file at this path with a different size or SHA-256. Check the target path and the version of `local.svs.extender`, then select **Shared test stand** and reopen the plan. Each folder has its own files. The check left the game folder unchanged.

If the same conflict appears on the stand, open its installation status. Roll back any active installation through the manager first. If you cannot identify a remaining file, keep the report and check the client setup. Avoid deleting a DLL based on its name alone.

## 2. Prepare the search

1. Take a [snapshot](snapshots.md) and write down the symptom to test. For instance, two sources propose different buy prices for the same rifle.
2. Finish other tests and [roll back the active installation](deployment.md). Open **Mods → Import and profiles…**. Scroll to **Shared test stand** and click **Refresh stand status**.
3. Click **Find a conflict…**. If the button is disabled, check for enabled packages, an available client and [trust decisions](trust.md). Hover over the button for a package restriction.
4. In **Find a conflict**, check the profile, active mod count, stand path, IDs and versions. Review the whole set if an executable file warning appears.

Both modes can temporarily install compatible sets on the shared stand. The manager checks rollback after every trial. The game stays closed. If you only need information about an overlap, start in **Conflicts**.

## 3. Find an overlap automatically

For the `Armory` exercise, open **Conflicts** and click **Reset selection** for `DbItem/200602/money_buy_`. This changes the profile’s decision. Confirm that one conflict remains unresolved and return to **Find a conflict…**.

Choose **Automatic**. The manager checks the first unresolved overlap, reduces the set of participants and repeats the remaining combination. The log shows **Blocked before install** for sets that cannot be installed. The search keeps required dependencies. In `Armory` both buy price edits require the same `local.svs.studio.fields` adapter. That explains why the adapter remains among the dependencies as the set gets smaller.

After the search return to **Conflicts**, choose the intended price and check the sell price of 360 under **Effective fields**. The user decides which value wins. If several conflicts were outstanding, repeat for the next one.

## 4. Check a single symptom manually

Resolve all file and field conflicts before starting a **Guided check**. Use the appearance of a `duration` value of 8 in the `guide.radio` settings from the [profile settings](profiles-data.md) example as a practice symptom. Its default value is 4. This exercise identifies the source of a setting. The value 8 is valid.

1. Select `Radio` and open **Find a conflict… → Guided check**. Read the path on the first line of the log. Open that test client in File Explorer.
2. At every prompt look for `BepInEx/plugins/StudioSettings/guide.radio.svssettings.json`. If present, reopen it for reading and check `values.duration`. Close it before continuing. Leave its contents unchanged.
3. Choose **Problem present** when the value is exactly 8. If the file is absent or the value differs, choose **No problem**. Use the same criterion throughout. If you cannot read the file, stop and check why.
4. Compare the **Baseline**, **Full profile**, **Subset** and **Repeat** rows. If the base client already has the setting, the first trial will reveal it. If the file appears only with `guide.radio`, check that package first.

**Stop** requests cancellation and a rollback check. Wait for **Stand restored. Profile unchanged.** and click **Back**. If rollback fails, check the [stand journal](deployment.md) before proceeding.

## Interpret the result

| Result | Next step |
| --- | --- |
| Reproduced | Record the reported IDs separately from the dependency list. Check each participant’s version and settings. A combination of mods may cause the conflict |
| Problem occurs even without profile mods | Check base client files and changes retained during rollback |
| No matching problem found | The full set did not exhibit this symptom. A different symptom needs a separate check |
| Problem did not recur on repeat | Check that the conditions, file path and version are consistent. Make sure you are reading a fresh copy |
| Other conflicts prevented some checks | Resolve blocking overlaps and repeat |
| Stopped or reached the 160-trial limit | Results are incomplete. Keep the log and retry with a smaller set and its required dependencies |

For an [issue report](reports.md), keep the version list, symptom, trial numbers, responses and final status line. Check for personal paths before sharing.
