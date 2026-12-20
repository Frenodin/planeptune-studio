# Your first script. A greeting from Lastation

Send a short greeting from Lastation. First check the message in a simulated map entry. Then locate the package and verify its dependencies. Leave the game closed for this exercise.

> This lesson follows the **First mod** button under scripting. To edit an item without code, [try the Beam Saber discount](make-mod.md).

## Check the game folder

The three-step wizard opens on first launch. To repeat it, press **F1** in the main manager window and choose **Build your first mod**. If the path comes from settings, change it in [General → Folders](settings.md).

On first launch click **Browse…** and select `neptunia-sisters-vs-sisters.exe`. Its parent folder fills the path field. When opened from F1 the field is read-only. Use Settings to select another game folder directly. Click **Check SvS Fix**. On first launch, **Skip** skips the exercise after verifying the installation. For failed checks see [startup errors](errors.md).

## Change the greeting

1. Enter **Lastation relay online!** The field accepts up to 80 characters. An empty message cannot be built.
2. Compare the code beneath the field with the sample. The wizard escapes quotes and backslashes in your message for you.
3. Click **Build mod**. **Local preview** should show your notification for the `field.enter` event.
4. Click **Open folder** and note the package location. Select **Done**.

```lua
svs.on("field.enter", function(e)
    svs.ui.notify("Lastation relay online!")
end)
```

The event fires when you enter a map. The handler has no map ID check, which makes it useful for testing notifications in general. The wizard simulates a single event.

## Locate the three files

In an empty export folder the wizard creates `First Mod\local.welcome`. On repeated runs it chooses a free name such as `local.welcome2`. Use the actual path shown at the last step.

| Path inside `local.welcome` | Purpose |
| --- | --- |
| `local.welcome-1.0.0.svsmod` | Finished package to import into the manager |
| `Scripts\local.welcome\main.lua` | Source to open in the [Lua editor](script-start.md) |
| `Scripts\local.welcome\script.json` | ID, version, events and processing order |

To edit the message, keep the source in a working project. Increase the version if you build another variant under the same ID. Compare greetings in the local preview before updating your profile.

## Check the set in the manager

Create a [separate profile](profiles.md) called **Lastation**. Open the library and import your greeting alongside the two packages from `SDK\Runtime` in the active Studio version. The filenames below are from 0.1 Beta.1.

| File | ID and version read by the manager |
| --- | --- |
| `local.svs.extender-1.0.0.svsmod` | `local.svs.extender` 1.0.1 |
| `local.svs.studio.lua-1.5.0.svsmod` | `local.svs.studio.lua` 1.5.1 |
| `local.welcome-1.0.0.svsmod` | `local.welcome` 1.0.0 |

Both SDK packages contain newer versions than their filenames suggest. Use the version on the package card to [check dependencies](dependency.md). Our empty profile ended up with **3 active packages and 6 files**. If a [trust prompt](trust.md) appears, review the author, origin and contents of the package.

You can stop here. Building and importing leave the game closed. To try it in a client, follow [deployment and rollback](deployment.md).
