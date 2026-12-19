# Update one file and switch back

Replace just `main.lua` in your own `local.welcome` package. Keep its descriptor and the rest of the payload intact. Then build an update between the releases and check whether it is worth distributing separately.

## 1. Replace an existing file

[Build the greeting](first-mod.md) and enable version 1.0.0 in `Lastation`. Save the following text in a separate working folder as `Welcome.lua` in UTF-8. The measured file uses LF line endings and a single final newline.

```lua
svs.on("field.enter", function(e)
    svs.ui.notify("Lastation relay #02 online!")
end)
```

1. Open **Mods → Import and profiles…**. Select the enabled greeting 1.0.0 and click **Update file…**.
2. Select the internal path ending in `local.welcome/main.lua`. Use **Replacement file…** to select `Welcome.lua`. The name on your disk can be different.
3. Enter an unused version, **1.0.1**, and click **Preview size**. Our test added **one payload file of 88 B**. With the index and release metadata the library grew by **2.18 KB**. Encoding, line endings and existing library contents affect the numbers.
4. Click **Update in profile**. Review the origin of the file when prompted. Select the new version in the library and open **Trust…**. Click `main.lua` and look for `#02` in the source.

If the change is refused, check that you selected the active release, used a higher version number and supplied different bytes. A local rebuild does not inherit the original author’s signature. To add or remove paths, rebuild the package from source.

## 2. Compare with the previous release

Return to **Mods** and search for `welcome`. Both releases appear. Select **1.0.0** in the version selector and click **Use version**. After reviewing the code, check that 1.0.0 is enabled again. Switch back to 1.0.1 the same way.

This changes the library profile. For an installed client, review [deployment and rollback](deployment.md) separately. To restore a precise setup involving several packages, use a [snapshot](snapshots.md).

## 3. Build a .svsdelta update

Select the **new** 1.0.1 release in the library. Click **Create update…**, set **From version** to 1.0.0 and choose a new output file. Click **Build .svsdelta**. The report marks changes with `Δ` and removals with `−`. Hover over the report to see both hashes and the full list.

Our update was **1,968 B** (1.92 KB) while the entire package was **1.26 KB**. For a mod this small it is simpler to send the full package. Deltas are most useful for packages with large unchanged files.

## 4. Check the update in another profile

Enable the exact original 1.0.0 release in `Radio`. Choose a single `.svsdelta` in the library and click **Preview size**. Check the ID, versions and paths. Confirm **Import into profile**, then **Verify profile**. In the verified setup Radio used 1.0.1 while Lastation stayed on 1.0.0.

The original archive must have the expected SHA-256. Matching names and versions alone are insufficient. If the matching base is unavailable, obtain the full `.svsmod`. See the [command line procedure](cli-updates.md) for batch checks.
