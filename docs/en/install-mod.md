# Add a mod to your game

Use this guide if you already have a `.svsmod` file or just [built the saber discount](make-mod.md). We'll put the files in their own profile and check that they work together. You can do that without making a copy of the game.

If you still need the editor, start with [installing Planeptune Studio](install.md). If you’ve played with mods before, [back up your saves](recovery.md) before changing profiles.

## Identify what you received

If the author shipped a ZIP, extract the outer ZIP to a separate folder. Enable filename extensions in File Explorer. Leave the `.svsmod` files intact.

| What you see | Next step |
| --- | --- |
| One or more `.svsmod` files | Read the author's requirements and choose a complete set for your version. Our example uses two packages. |
| `.svsdelta` | An update for a specific release. Find the base version in the library and [check compatibility](updates.md). |
| `Project.svsstudio.json` or `Records.svsdata.json` | Editable documents. Ask for a build if you just want to play. |
| `Packages`, `Files` and `project-output.json` | Output from a project build. The manager imports packages. For Files, follow the author's separate instructions. [Inspect the build](project-build.md). |

Renaming a file does not convert it. If you only received a `.bundle`, confirm the version and installation instructions first. Replacing an original file by hand can prevent the catalog from opening.

## Add the files to a separate profile

1. In the manager, open **Mods → Import and profiles…**. In the **Mod library** click **New profile…**, enter an unused name such as `Saber` and click **Create profile**.
2. Check the name and the empty profile count at the top. Click **Choose packages…**. Select compatible files from a single release. Hold **Ctrl** for multiple files.
3. Review the estimate. Click **Preview size** if needed. The discount uses `local.svs.studio.fields` and `local.svs.records.…`. Other mods may have different requirements.
4. Click **Import into profile**. Compare the author, versions and executable files with the mod description. If the code is unfamiliar, click **Cancel**. [How to review code](trust.md).
5. Click **Verify profile** and wait for confirmation that dependency and checksum checks passed. This does not launch the game.

<!-- shot:saber-empty -->

<!-- shot:saber-verified -->

## Check the active version

Return to **Mods**. Check the profile name at the top left. For a check without a test stand, select **Installation target → Game folder · view only**. Make sure the intended packages are checked. Inspect **Conflicts** and **Deployment plan**.

If you changed a field, check **Effective fields**. Our price should be 600. Mods with models, audio or scripts may have no rows here. Compare their planned paths with the author's notes. If you see competing prices, [pick a single change](mod-help.md#s5).

<!-- shot:saber-result -->

**You can stop here without launching the game.** Your profile is saved. Sending someone a screenshot or a file list alone won't give them the actual packages.

## Deploy to a test client

The next steps require disk space and write files. They describe the current Studio workflow. The discount demonstration stopped after checking the profile.

1. Back up mods, projects and saves. Close the game. Reuse an existing **Shared editor stand** if you have one. The profile stand belongs to a separate configuration system.
2. To create a shared stand, go to **Settings → General**. Set the game source and choose an empty **Shared editor stand** folder outside the game. Check for `BepInEx/interop/Assembly-CSharp.dll` after loader initialization. Allow space for roughly one game copy. Click **Prepare…**. When prompted, choose your own manual save from free exploration. Check the destination and size, wait for the copy, apply settings and reopen the editor. [Save and disk requirements](stand.md).
3. Under **Mods**, select your profile and **Shared test stand**. Hover over the selector to check the path. Go to **Deployment plan → Apply and roll back…**.
4. Click **Refresh stand status**. If a different set is installed, identify the profile that owns it and use its rollback first. Stop if you're unsure.
5. Click **Check disk space**. Confirm the profile and destination before clicking **Apply to stand**. Review any code warning. Wait for the report and refresh the status again.

The files should now appear installed on the selected copy. To check the actual game, launch that test client. Your regular Steam folder is separate. For the saber discount, visit the weapon shop on a save where the weapon is already available. Just check the buy price. There is no need to make a purchase. Changing a price won't unlock the item.

## Disable a mod or roll back

- **Only changed a profile?** Clear the checkbox for the data package under **Mods**. Check dependent mods and the impact on saves. For [our exercise](make-mod.md#s8), verify that the price disappears from Effective fields.
- **Deployed to a stand?** Close the game. Open the stand section of the library and check the profile recorded in the journal. **Roll back installation** removes the deployed set as a unit. If anyone edited a file after deployment, [review rollback choices](deployment.md#s4) before replacing anything.
- **Removing one mod from a deployed set?** After rolling back, disable the package, verify the remaining dependencies and apply the revised profile. Keep shared components that other packages still need.

Rollback restores client files. A game save may still contain progress made with the mod active. To reverse that progress, you'll need [a backup of the save](recovery.md).
