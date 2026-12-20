# Where did my mod go?

Find the last step that looked right. These checks use the [saber discount](make-mod.md) as an example. Each one tells you where to look next.

If Studio opens, jump straight to the symptom. [Missing edit](mod-help.md#s2) · [Missing file](mod-help.md#s3) · [Two prices](mod-help.md#s5) · [Nothing changed in game](mod-help.md#s6).

## Studio cannot find the game or the fix

**SvS** stands for *Neptunia: Sisters VS Sisters*. For this Studio release, use Steam build `11797782` on Windows 10 or 11 x64 with .NET Framework 4.8. Close the game and back up your projects, mods and saves.

1. Browse the local files of the game in Steam. Look for `neptunia-sisters-vs-sisters.exe`. The containing folder is your game source.
2. If you haven't configured the loader, download [SVS Fix by Frenodin](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1). Select the game folder in `SVS-Fix-1.0.1-Setup-x64.exe`. It includes BepInEx IL2CPP. Setup 1.0.1 can report plugin version 1.0.0. If Studio accepts it, there is no need to reinstall.
3. Download `Planeptune-Studio-0.1-Beta.1-Editor.zip` from the [Studio release](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1). Extract it and run `Planeptune Studio Setup 0.1 Beta.exe`. Keep the same game source. For a first installation, select an empty Studio destination outside the game folder. Click **Check again**, **Install**, then **Open**.
4. Open **Game editor**. If the catalog can find `200502`, [start a project](make-mod.md#s2).

**The existing loader installation is incomplete.** Check the game folder for four nonempty files, `winhttp.dll`, `doorstop_config.ini`, `dotnet/coreclr.dll` and `BepInEx/core/BepInEx.Unity.IL2CPP.dll`. For a partial install, [identify the loader conflict](errors.md#s2). Avoid mixing DLLs from different distributions.

**Unknown file version.** Save the path and reported checksum. Check your game build, installed changes and the [recovery procedure](errors.md#s3). Steam verification may replace modified game files. Back them up first.

## I saved, but the card still shows 750

Open **Mod project**. Select **Saber discount**, click **Open**, then **Back**. Selecting a name alone does not switch projects. Open **Record editor → Items**, type `200502` and click **Find**.

- This window shows 600 while the catalog shows 750. You're seeing your edit and the original. [Build the package](make-mod.md#s5).
- Both windows show 750. Check the project name and any available draft. If you entered a value without clicking **Save**, repeat the edit and save.
- You want to restore the original price in your project. [Save a project version](project-versions.md) first. **Reset record** removes all changes on this row. To undo just the price, type the original value and save.

<!-- shot:saber-undo -->

## I cannot build or find my package

A disabled **Fields .svsmod** button often means you still have unsaved edits or there are no saved differences. Click **Save** and read the count. Expect one modified record if you only changed the price to 600.

If you see **Use table export for this change**, note the type and ID that follow. Open that category and tick **Modified**. Beta.1 supports buy price, sell price and stock limit on existing items. Existing skills support power, break, hit count and AP. One extra field in another record can change the export method for the whole document.

Keep your previous work. For a simple discount, use a fresh project. If you want all the changes, [inspect the full build output](project-build.md). Filtering the list will not filter the export.

Already built the files? Go to **Mod project → Open folder** and find `Exports\Fields`. Each export has its own subfolder. If there are several, compare the times and contents, or export again and copy the new path at the bottom of the window.

## One mod gave me two files

One file contains your price. The other contains the shared component that applies it. In an empty profile choose both from the same build. If the component is already present, check its ID and version against the requirements. Previewing the same files again gave us **0 new files and 0 B**.

If you received something else, [identify the file type](install-mod.md#s1) first. Stop and check the source if you see an unexpected code warning.

## I updated the price and now have two offers

I built a price of **600**, saved **650** for the same saber, and exported it again. In Beta.1 the data package gained a different ID. Previewing it in the first profile produced **one conflict** on `DbItem/200502/money_buy_`. The preview left the profile unchanged.

**Before import**, you can choose a separate profile for the second build. **If both are already enabled**, open **Mods → Conflicts**, find that key and select the price you want. Check for zero remaining conflicts, then review **Effective fields**. If you changed other fields, check each one. To reconsider a decision, click **Reset selection**.

## The profile says 600 but nothing changed in game

1. In **Mods**, check the profile name and checkboxes. **Enabled 2 of 2** describes the profile. It does not confirm that the files reached the test client.
2. Check **Installation target**. **Game folder · view only** lets you inspect files with deployment disabled. An absent file in this view is no reason to copy it manually.
3. Seeing `The system cannot find the path specified` in the **Shared test stand** section? We saw this before preparing a stand. To check the packages, [inspect the effective fields](make-mod.md#s7). To test in the game, confirm the client path and [prepare your stand](install-mod.md#s4).
4. If you already deployed, refresh the stand status. Make sure the deployment target is the same client you launched. Check that the shop already offers saber `#200502` and you're looking at the **buy** price. The sell price is still 375.

Still stuck? Include the Studio version, game build, step, expected result and actual error in your [report](reports.md). Hide personal paths and account information in screenshots.
