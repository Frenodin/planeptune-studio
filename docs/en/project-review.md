# Review a project before building

**Project review** answers three questions. What changed compared with the game? Where else is a record number used? Can the saved documents be built together? All three checks run without launching the game.

## Compare with the game

1. Save changes in the individual editors. Open **Mod project** and check the title and **Contents**. This example uses [Northern Patrol](project-start.md).
2. In **Project review**, click **Compare with game**. Find `Heroes/46.svshero.json` and the `DbCharaPlayer` change from 6 to 46. This identifies the new hero based on Uni.
3. For `Records.svsdata.json`, check `item/id` from 200602 to 603106. Check the `buy`, `sell` and `tec` fields, then the item in `shop/95606`.
4. If the values differ from what you expected, open the relevant editor and check its fields and document path. Compare again after saving.

The comparison shows the details available for each editor. For a hero these can include the name, description and assigned forms. For a detailed comparison between two saved states of the same project, open [Versions](project-versions.md). The report does not show the final mod load order.

## Find references to a number

Enter `603106` or `#603106` in the ID field and click **Find references**. Look for the key `item/603106` and the shop reference in `shop/95606` within project documents. For a built-in example, enter `100003`. Look for the item among rewards, such as order #2020002.

Search covers project documents, game tables, locators and scene command arguments. Check the category, table or file, record number and field path in each result. Scene matches include the language, line number and command. The same number can identify unrelated things. A number in project text can also match.

A warning about reading a scene by address from a modified file means Studio found it another way. Export still requires compatible source data. For **Skipped source**, check [Diagnostics](project-diagnostics.md) before concluding there are no references. For quests, also use [Quest chains…](story-chains.md).

## Test export

Click **Test export**. Studio builds temporary outputs, checking records, references, targets and output compatibility. This command leaves no permanent build. It also checks available ID reservations for the records document.

| Marker | How to read it |
| --- | --- |
| `✓` | The step passed. Check the names and output count. |
| `–` | This document has no remaining changes to export. |
| `×` | Fix the indicated document, data or collision and repeat the check. |
| **Editor only** | A world file was checked for use in Studio. Its contents do not become a game package. |

The line count can differ from both the number of documents and the output count. Looks may build together and merged tables generate extra lines. In a project consisting only of world files, a successful check does not guarantee any game output.

## A verified combined build

A separate two-document example was checked in Studio 0.1 Beta.1. Vega #46 uses Uni #6 as her prototype, with built-in models and default growth. Lookout #7301 was created from the weak Dogoo #110 for encounter #1031 on map #103002, locator 15.

The test returned two lines and zero errors. The encounter produced three packages and the hero four. Both use `local.svs.extender`, so `Packages` contained six files. All six checksums matched `project-output.json` in both the Russian and English builds. Verification required no package deployment or game launch.

If there are no errors, proceed to [building and checking the output](project-build.md). For your own encounter, use the actual numbers from the [encounter editor](world-encounter.md).

## Two errors after importing a map

After importing [Game Maker map 1110](import-maps.md) into a project with record edits, the review showed six lines and two errors. The `.svsworld` file already had a check mark. The missing files ended in `.010.svsnav` and `.020.svsnav`.

1. In the import window choose **Open map…** and select the saved `.svsworld`.
2. Select `010`. Expand **Walkability · NavMesh** and click **Build and save NavMesh**. Wait for the triangle count. Repeat for `020`.
3. Return to **Project review** and click **Test export** again. In this example the result was six lines and zero errors. Both navigation files appeared next to the map.

An “Editor only” label means the source document is checked separately. To package the prepared section, use [export in the map window](world-sections.md).
