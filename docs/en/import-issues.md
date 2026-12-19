# Troubleshooting imports

Identify where the workflow stops. Folder validation, indexing, individual previews, project preparation and export use different parts of Studio. To isolate the cause, repeat the last successful step and the first failing step.

## The folder passes validation but the list will not open

1. Check the platform and edition in the [compatibility table](import-support.md). The **✓** check looks for a few characteristic files. During reading, Studio checks archives, internal tables, versions and dependencies.
2. Check the folder level. Ninja Wars accepts `GameData`, Game Maker needs the parent of `Neptunia Game Maker REvolution_Data` and Unlimited needs the parent of `Data`.
3. Verify that the files are complete. PS3 requires the expected CPK set, Virtual Stars needs DAT and CSH pairs and Unlimited needs all layers through the version in `MASTER_VERSION`. Keep original names and directory structure.
4. After changing a path, click **Apply**, return to the edition and click **Refresh**. For stale [cross-game search](import-browser.md) results, also enable **Rebuild index**.

## The list opens but the asset is missing

| Symptom | Check |
|---|---|
| Only sounds are visible | Click **All files**. Bank and media views use separate indexes |
| A previous query returns when you change category | Select the game root, **Base and DLC**, **All categories**, then clear the field. The browser remembers views by section |
| A number finds a different file | Search by path or paste the full ID. In [mk2](import-mk2.md) the row number can differ from the CPK entry number |
| Several files match | Compare archive, language and scope. [Sega Hard Girls](import-shg.md) can have one path in two base PAC files |
| The item, image or whole map action is missing | Check [action availability](import-support.md) and the precise entry format. Unity requires a scene or scene bundle at the supported quality |
| A repeated search gives no results | Compare visible and total counts. Clear any archive restriction in the source tree |

## The wrong model opened or a part is missing

**View in 3D** acts on the highlighted row. **Model · 3D** and **To hero wizard** use the profile at the top. Select it again and verify the forms label. For motion, use the [button beside the clip](import-motion.md).

Compare **File only** and the set. Click **Show full set**, check missing paths on the right and follow [related resources](import-links.md). A single camera node, expression entry or utility model without geometry may only open as data. For duplicate names, check the character ID.

Reselect equipment after changing forms. For an incorrect pose, compare the reference pose with the first frame, then check [bone mapping](import-bones.md). If combat assignments reset, check whether you changed the character or the growth checkbox.

A clip with `Bad clip timing` failed the timing check. For instance, [Rom in Victory](import-victory.md) has an HDD clip `110` that failed during preview. Try another clip from that form before adjusting the skeleton.

## The resource is visible but missing in the game

- [Media](import-media.md) saves locally. A voice needs a WAV in the hero project. For music or a sound effect, assign HCA in the media editor. For movies, check the container, duration and compatibility with the destination entry.
- A [hero](import-heroes.md) needs a saved project and all linked packages exported. Check appearance, motion, growth and skills separately. Unassigned slots can inherit prototype settings.
- A [map](import-maps.md) in `.svsworld` is a project. Check the section, SvS ID assignments and the count of editor-only objects, then export the intended section or set.

## Describe a reproducible failure

Record the Studio version, game and platform, edition and DLC, full **Copy ID** string, browser path, character number and form. For motion add the clip name, for media the track number, for a map its code and section. Include the steps and exact error text. This is usually enough for a first review without game archives or personal paths.
