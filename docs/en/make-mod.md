# Your first mod without code. A cheaper Beam Saber

Make a mod without writing code. Change the **Beam Saber MK-2** from **750 to 600 credits**, check the result in the manager, then turn the discount off and back on. Keep the game closed throughout this lesson.

## Before you begin

You'll need **Planeptune Studio 0.1 Beta.1** with a working catalog and the Windows Steam version of *Neptunia: Sisters VS Sisters*, build `11797782`. If you're setting up Studio for the first time, [start here](mod-help.md#s1). You can leave the test client for later.

<!-- shot:saber-result -->

A **project** is the work you can reopen tomorrow. A **package** is a `.svsmod` file the manager can read. A **profile** selects which packages belong together. We'll use an empty profile named `Saber` so that your normal set of mods stays intact.

> Already have a .svsmod file from another author? [Follow the installation guide](install-mod.md). This lesson builds a new one.

## Create an empty project

1. Click **Game editor** in the manager. Wait for the catalog. If the welcome wizard offers to build a greeting, you can click **Skip** after verifying the installation. That’s a [separate Lua exercise](first-mod.md).
2. Open the three-line menu at the top left of the editor. Choose **Mod project**. The **Open project…** button at the top opens encounter documents.
3. In **New project name** on the right, type `Saber discount` and click **Create**. If the name is taken, add a number. The title now includes your project name. An empty **Contents** tab is expected.
4. Click **Back** and let the catalog reload. If the menu covers the search box, collapse it with the same button.

<!-- shot:saber-navigation -->

<!-- shot:saber-manager -->

<!-- shot:saber-new -->

<!-- shot:saber-project -->

Why start fresh? The export includes all saved changes in the record editor. Searching for the saber only narrows the list on screen.

## Find the right weapon

1. Type `200502` in **Name or ID** on the left. Select **Beam Saber MK-2**. If you see no results, choose **All records** and remove extra spaces.
2. Check three numbers in the card. The game ID is **200502**, the buy price is **750** and the sell price is **375**. If you see other values, check the selected installation and project before following this example.
3. Open the menu on the left and choose **Record editor**, marked with a pencil. Check the header on the right. If it shows a different item, choose **Items**, type `200502` in this window's search box and click **Find**.

<!-- shot:saber-selected -->

<!-- shot:saber-records -->

The price belongs to the item. Shop row `#91017` identifies an offer for this weapon. Every offer using the item's price will inherit your change. Where and when the weapon becomes available stays the same.

## Change one field

1. In **Buy price** on the right, select `750` and enter `600` with no currency symbol. Leave **Sell price** at `375`. **Create copy** would make a new item. Keep **Stock limit** at 99.
2. Click **Save** at the bottom right. Look for **Saved · modified 1**. This writes to your project. The game, library and profile are still untouched.
3. Click **Back**, then open **Record editor** again. Find `200502` and tick **Modified**. A dot should appear before the ID and the buy price should read **600**.

<!-- shot:saber-price -->

On the computer used for the screenshots, item names and descriptions in the editable fields are in Russian. The field labels and item ID still match. Leave the text fields as they are.

Seeing **750** again in the catalog is expected. The catalog reads the original game data. Your **600** is in the record editor for the selected project. [Find your saved edit](mod-help.md#s2) if that also shows 750.

## Build the files

Click **Fields .svsmod** in the upper right. Wait for the message asking you to import both packages. It should end in **Fields 1**. Copy the path at the bottom before closing the window. Paste it into the address bar in File Explorer and press **Enter**.

<!-- shot:saber-saved -->

<!-- shot:saber-done -->

The folder for this project ends in `Exports\Fields\<build folder>`. Look for **two files** and keep them together.

| Filename starts with | What it contains |
| --- | --- |
| `local.svs.records.` | Your discount. Our data package was 1,031 bytes. The suffix depends on the changes. |
| `local.svs.studio.fields-1.1.0` | StudioFields, the shared component that applies your change. The discount needs this component. |

**Button unavailable?** Finish editing, save and check that at least one value differs from the original. If Studio requests **Export tables**, check the other records. A new item, a name change or modified stats need a different export. [Keep those edits intact](mod-help.md#s3).

## Add the discount to a profile

1. Return to the game editor and open **Mod library** from the left menu. Click **New profile…**, enter `Saber` and click **Create profile**. Select it in the top list. The profile count should be zero even if other packages appear in the library below.
2. Click **Choose packages…**. In the folder you just opened, hold **Ctrl** and select both files. Click **Open**. If Studio doesn't start calculating automatically, click **Preview size**.
3. Wait until the packages are ready. Expect two packages in this empty profile. Adding the exact same files again can take zero extra space.
4. Click **Import into profile**. If Studio asks you to review code, compare it with the screenshot below.

<!-- shot:saber-openlibrary -->

<!-- shot:saber-profile -->

<!-- shot:saber-empty -->

<!-- shot:saber-trust -->

For the files we just built, the warning lists **one** executable component, `BepInEx/plugins/StudioFields/StudioFields.dll`. Only click **Continue** if these are your own files, you trust your Studio installation and the list matches. A matching filename alone cannot establish the origin of a downloaded file. Choose **Cancel** for an unknown source or an unexpected file.

## Check the result

1. In the library, click **Verify profile**. Look for confirmation that dependency and checksum checks passed for two packages.
2. Click **Back** in the library and again in the editor. Open **Mods** in the manager. Select `Saber` under **Mod profile** and choose **Game folder · view only** as the **Installation target**. We won't install anything here.
3. Open **Effective fields** and select the saber `#200502`. Compare the three rows.

| Field | In game | In profile |
| --- | ---: | ---: |
| Buy price | 750 | **600** |
| Sell price | 375 | 375 |
| Stock limit | 99 | 99 |

<!-- shot:saber-verified -->

<!-- shot:saber-result -->

**You have finished the core lesson** if the profile shows 600 with no conflicts. The manager has read your discount. To check a running shop, you need a client with the profile applied. That's a [separate test stand step](install-mod.md#s4).

## Turn the discount off and on

1. On the **Mods** tab, clear the checkbox for `local.svs.records.…`. Leave `local.svs.studio.fields` enabled. Other mods may need it.
2. If the **Save impact** dialog appears, check the package and dependent mods. In this isolated profile we never ran the game or used a save slot. **Disable without slot check** is an option for this exercise. Back up and check the slot before changing a profile used for play.
3. Check for **Enabled 1 of 2**. The saber will disappear from **Effective fields** because nothing changes it anymore. Both packages remain in the library.
4. Enable the data package again. Confirm **Enabled 2 of 2** and the 600 price.

<!-- shot:saber-toggle -->

<!-- shot:saber-disabled -->

<!-- shot:saber-off -->

To remove the **project edit**, open record `200502` and choose **Reset record**. This removes every saved change to that row. The exported files and profile stay intact. If you already deployed to a test stand, [roll back the deployment](install-mod.md#s5).

## Change the price again

Try `650` next. Open **Mod project**, select **Saber discount**, click **Open**, then **Back**. Edit, save and export again. Copy the new path. Create a **separate profile** called `Saber 650` and select both files from this new folder.

In Beta.1, the package ID depends on the edits. Previewing a second price in the profile that still had 600 enabled produced one conflict. The manager now had two answers to the same question. Use separate profiles to compare them or [resolve competing prices](mod-help.md#s5).

Ready to [share the discount with a friend](transfer.md#s4)? Choose the profile with the price you want. The sharing guide includes a file list, sample description and a check in an empty library.

### Try it yourself

In a new empty project, change only **Sell price** to 300 for the same saber. Check it in another empty profile. Expect a buy price of 750, a sell price of 300 and a stock limit of 99. If the buy price is still 600, check the project name and the packages enabled in that profile.

Next, learn [how to add an item to a shop](hero-shops.md). If a change seems to be missing, [trace it from the project to the game](mod-help.md).
