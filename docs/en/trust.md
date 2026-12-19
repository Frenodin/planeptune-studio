# Review code and trust a mod

A `.svsmod` can include tables, Lua, DLLs and other executable code. Check the source of a file before installing it. Importing into a library and running the game are separate steps.

## Understand a warning

Import your [greeting](first-mod.md) and check **Review executable files**. Expect `local.welcome`, its version and `BepInEx/plugins/StudioLua/Mods/local.welcome/main.lua`. That path should point to your script. Field edits use another path, `BepInEx/plugins/StudioFields/StudioFields.dll`. This adapter reads changes prepared by the editor.

If an unexpected plugin appears, click **Cancel**. Ask the author to describe its purpose and provide a source link or a published checksum. Compare that information with your copy. Installation can show another code review that includes dependencies.

## Check the selected package

1. Open **Mods → Import and profiles…**. Select the profile and a specific version, then click **Trust…**.
2. Compare the ID, version and **package** SHA-256 with what you expect. The **certificate** fingerprint identifies the signer and has a different purpose. Check the dependencies separately.
3. Select each file on the left. The right pane shows its path, class, size and checksum. You can read Lua source without executing it, up to 64 KiB of UTF-8 text per package. If the preview is unavailable, inspect the source separately.
4. Compare your `main.lua` with the project source. Click **Back** to leave the existing rule unchanged.

## Interpret the status

| Status | Action |
| --- | --- |
| Unsigned | Verify the origin independently. Your own build without a certificate will show this status |
| Known key | Studio recognises the key. Still check the code’s purpose and version |
| Unknown key or outside the validity period | Confirm the release and certificate details with the author |
| Package changed | This archive differs from the one you approved. Check its new hash and file list |
| Signer changed | Compare the current and previous certificates. Find out why the signer changed before approving it |
| Blocked | This profile blocks the ID. Review the decision if it was unintentional |

**Block in profile** covers every version of that ID in the selected profile. **Allow this release** covers only the exact archive. If a button is disabled, check which version the profile uses and whether the rule already applies.

A rule is checked at deployment. Changing trust leaves any previously installed files in place. To remove them, close the game and [roll back the installation](deployment.md). A matching hash confirms that the bytes match the reference. Code behaviour still needs a separate review.
