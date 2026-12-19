# Create a playable hero

Build Vega, a ranged scout who uses Uni’s moves. A prototype, a free number, a name and a description are enough for the first export. You can add custom models, voices and combat rules to the same project later.

## Create the project

1. Open [Uni’s card #6](hero-cards.md) in the catalog and click **New hero**. On the **Character** tab, choose **+ New hero** under **Hero project**.
2. Check **Prototype**. Vega inherits Uni’s normal and HDD forms, base stats, starting gear, growth and a copy of her unlock rules. **View prototype in 3D** shows the original Uni. Inspect your own models on **Models and forms**.
3. Enter ID `46` if available, or keep the suggested number. Valid IDs run from 15 through 99. Lower numbers are reserved. The wizard checks saved hero projects, so check other mods in your profile for hero ID conflicts as well.
4. Enter “Vega” as the name and “A scout who covers the team from a distance” as the description. Both fields are required. Use one line each, up to 48 characters for the name and 240 for the description.
5. Clear **SDK ornaments and palette** for the first comparison. To help distinguish Vega later, enable it and set **Crystals** to `#60CED4` and **Trim** to `#E9DEA9`. The swatches show your colours. For individual textures on an imported form, use [Part colours](hero-forms.md).
6. Click **Save**, or use `Ctrl+S` with the default shortcuts. For this example, expect #46, models 600 / 610 and 27 unlocks in the status line. The path at the bottom should end in `Heroes/46.svshero.json` under your projects folder.

## Reopen Vega

Click **New hero** again on a hero card and select Vega in the project list. A saved hero’s ID is read-only. Check the name and prototype before editing [levels and combos](hero-combat.md), [forms](hero-forms.md) and [portraits](hero-media.md). Save before switching projects. When moving the source files, keep `Heroes/Assets` with the JSON if you imported resources.

**Revert edits** restores the state at opening or the last successful save. If the wizard reports that the ID is taken or the project changed, reopen it and check the list. Two windows with the same JSON revision cannot silently overwrite one another.

## Build and check the package set

Click **Export .svsmod**. A successful export writes the project and reports the main archive path, file count, total size and number of reused packages. The output folder name includes the ID and part of the content revision. Use this folder to avoid mixing builds.

| Package in the folder | Purpose |
| --- | --- |
| `local.svs.studio.hero.46` | Vega’s definition, portraits and assigned media |
| `local.svs.extender` and `local.svs.heroes` | Shared hero dependencies |
| `local.svs.studio.heroes` | Studio’s playable hero adapter |
| `local.svs.studio.rig.…` | Included for external model bundles or related assets. Identical resources can be shared |

With no external models, this example should produce four `.svsmod` files. Import the set from **Mods** and check that all dependencies are enabled for the selected profile. The build verifies the archives. Party recruitment requires a separate check.

## When Vega joins the game

Use a copy of a save that predates Vega. On entering a map, the adapter adds her to the reserve. Check the reserve before looking at your active party. For a battle appearance check, keep Vega in the party, enter one fight with Dogoo #110 and end the run as soon as you have checked the model.

To return to the original playthrough, roll back the package set in the profile and load a save made before Vega joined. To continue a save that contains Vega, keep her package and dependencies enabled. Check which other heroes rely on the shared packages.

## If you cannot choose a prototype

The wizard lists eight heroes with separate HDD models. When starting from a guest’s card, choose an appropriate prototype manually. Imported progression or assigned move sets can lock the choice. Expand the report on **Character** to review matches, skipped skills, unlock levels and moves that retained their SvS versions.
