# Check a save before disabling a hero

Suppose your profile contains [Vega #46](hero-wizard.md) and you now want to continue without her. **Save impact** helps you find dependent mods and references to the hero in a selected slot. The scan reads one `.sav` file. It leaves the party unchanged.

## Check the slot

1. Close the game so the slot stays unchanged during the check. In **Mods**, select the intended profile. Locate the hero package `local.svs.studio.hero.46` and begin disabling or removing it from the profile.
2. In **Save impact**, verify the profile name, action, package ID and version. Studio first shows dependencies. Until you choose a slot, its references remain unchecked.
3. Click **Browse…** and select the intended `.sav`. Choosing a file starts the check automatically. If you type the path, click **Check**.
4. Verify the slot name and SHA-256. Under **Hero references**, find the package owner and #46. If you only wanted to inspect the report, click **Cancel**.

## Read the result

| What appears | How to respond |
| --- | --- |
| A dependent mod is enabled | An active dependent blocks disabling the package it requires. Review the chain and start with the dependent mod. Disabled dependents are listed for information. |
| **leader**, **battle #**, **partner #**, **roster #** | The slot contains references to this hero. Even after leaving the active trio, a hero may remain in the full roster. |
| **not found in the party** | The recognised slot has no such reference in the checked locations. Also check any other saves you intend to use. |
| **Unrecognized slot layout** | Studio could not read a known party structure. The number of references remains unknown. |
| No supported hero definitions or an unreadable definition | This package may use a different hero format. The report cannot rule out a save dependency on that mod. |

Party checking supports two known 7 MiB PC slot layouts. It cannot determine compatibility for inventory, quests, world state, Lua or other mods’ private data. In the Polaris example, Vega’s absence says nothing about item #603106 in the inventory.

### Three reports for Vega

The Meridian profile in this test contains four packages. Vega #46 needs `local.svs.studio.heroes`, which needs `local.svs.heroes`, which in turn needs `local.svs.extender`. Try to disable Extender first and Studio shows three dependency chains and blocks the action before you even select a slot.

The three files used to compare the reports are synthetic and contain no player data. Do not load them in the game.

- `VegaInReserve.sav`. ID 46 is the first partner and second roster entry. Checking only the three active fighters would miss both references.
- `StartingGroup.sav`. Studio recognised the structure and found no reference to 46 in the party. This result applies only to the checked positions in that one file.
- `NoPartyData.sav`. The layout is unknown. The report cannot tell you whether Vega belongs to the party. Click **Cancel** and select a suitable slot.

We clicked **Cancel** after every check. All four packages remained enabled.

## Keep a way back

If the hero is present, click **Cancel**. [Back up the save](profiles-data.md) with the current profile revision. To play without Vega, prefer a slot from before she joined. To continue with the same slot, keep the required packages enabled while any dependencies on the hero remain.

With a slot selected and no blocking dependencies, the window offers **Back up the slot, world, quests, Lua and profile revision**. On confirmation, Studio first backs up the slot, available companion files and current profile revision. Check the backup in **Mods** → **Saves…**. If the path, slot or profile changes, repeat the check.

**Disable** keeps the package in the profile in a disabled state. **Remove from profile** removes it from that profile. A button marked **without slot check** means player data was not examined. An enabled button does not imply compatibility. For recovery, restore the [mod profile](profiles.md) and a matching save version.
