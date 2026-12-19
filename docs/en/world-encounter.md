# Encounters, rosters and spawn conditions

Add one Dogoo to an existing battle in the lakeside forest. Then create a separate encounter on another map and tie it to story progress. Both exercises use the catalog, the 3D view and a saved project.

## Choose a starting point

| Command | Result |
| --- | --- |
| **Create enemy** on a character card | Starts a project with one clone at the current encounter. The initial selection when you open the editor is encounter `1021`. |
| **From catalog… → Add to encounter** | Adds another clone to a free slot in the current battle. |
| **Custom encounter in 3D** on the **Encounter** tab | Moves the current clone roster to a custom area. Stock enemies stay on their original map. |
| **Add encounter in 3D** | Keeps the previous encounter in the document and starts the next with a copy of the selected member. It gets a new ID and a separate placement. |
| **Custom encounter in 3D** on a character card | With a project open, adds an encounter starring this character. Without a project, choose a centre first and then create your first enemy from the catalog. |

The **Location** and **Encounter** lists change the target for the current roster. To switch between battles already in the document, use **Project encounters** at the top. Each battle ID and each map and locator pair must be unique within the project.

## First exercise in the lakeside forest

1. In the catalog, find **Dogoo #110**, level 1, 288 HP. Click **Create enemy** on its card. If another project is open, save it and choose **New project**. **Edit enemy** returns to the current clone of the same source.
2. On the **Encounter** tab, enter `Lookout` as the name. Keep the suggested free ID and original stats. Check that AI `#110` and attacks `#27` and `#28` are selected. Under **Victory rewards**, keep 30 EXP and set 24 credits, 4 Disc Coins and item `#100001`.
3. Under **Encounter placement**, choose **Geo Frontier Hill · Lakeside Forest Depths**, map `103002`. Select battle `1031`. Locator `15` and radius `13` m appear below.
4. Set **Clone position** to `X = 3`, `Z = 4`. The square at `0 · 6` belongs to stock enemy `#5050`. The coloured circle marks your clone in slot `1`. The **1 / 5** counter covers only slots available for clones.
5. Click [**Place in 3D**](world-formation.md), check the ground, set facing to `45°` and apply positions. Click **Save project**. Note the clone ID from **Encounter IDs**.

To practise with just one Dogoo, create a custom area. An existing battle keeps its stock roster. On Steam build `11797782`, the editor found 129 eligible stock encounters and 81 maps for custom areas.

## Second encounter by the lake

1. Keep the previous project open. Select **Uni #6** in the catalog and click **Custom encounter in 3D**. On map `103001`, pick a centre near `−47 · 6 · −56` and set a `6` m radius. Click **Use this center**.
2. Place Uni two metres along +X, set facing to `270°` and apply positions. Fine-tune the fields to `X = 2`, `Z = 0`. There are now two entries in **Project encounters**. A custom battle has six slots numbered 0–5. Uni occupies the first.
3. Set her up as the [Sentry](world-enemy.md). Choose **Active party → Up to two**. This caps the player's party for this battle. The leader stays, followed by available members in formation order with their partners. The game does not fill empty places. Other choices are **As in game**, **Leader only** and **Up to three**.
4. Click **Spawn condition → After the event is completed**. Enter `1020` or scene number `10020`. Select **Chapter01: rPhone** and click **Apply condition**. Save, reopen and check the condition summary.

Custom encounters support a condition on the completion count of story quest `#1020` in the player's save. **Before the event is completed** requires a zero count. **Always** removes the dependency. Search accepts words from either title, a quest ID or a scene ID. If the story state hides an encounter, check the condition before moving its centre.

### Add and remove members

**From catalog…** returns to search. Select a source with compatible AI and click **Add to encounter**. Studio assigns a free ID and a tentative position. Check it in 3D. Switch between clones by name and slot under **Encounter roster** or click a teal circle on the plan.

**Remove** deletes the selected clone. Slots are reassigned in list order. **Remove encounter** asks for confirmation before deleting an entire battle. These buttons preserve the last member and the last encounter. If switching between entries is blocked, correct the highlighted fields. A disabled location may have too few free slots for this roster.

## Open a project or recover a draft

Click **Open project…** or press **Ctrl + O**. In **Project file**, select an entry, paste a full path or click **Browse…**. **Open** or Enter with the list collapsed starts validation. **Close** and Esc dismiss the panel. In a collection, the first encounter opens initially. Studio may clear your catalog filter to find the first member's source record.

If you left valid unsaved edits, check the top of the list. Drafts from `.drafts/encounter-*.svsproject.json` appear first, newest on top. Studio waits about 0.8 seconds after a change before writing a draft. Invalid fields may be absent from the recovery copy. When you see **Draft recovered**, check the roster, X, Z and facing. Click **Save project** to create a new file and clear the draft. With a [mod project](project-start.md) active, an encounter file opened from outside it also saves as a new copy in the current project.

## Project file, export and rollback

- **Save project** or **Ctrl + S** checks the roster and spawns. A new filename begins with `Enemy-`, `Encounter-` or `Encounters-` and ends in `.svsproject.json`. Use **Ctrl + O** to reopen. Format 3 stores a stock encounter, 4 a custom encounter and 5 a list. A document can stay in format 5 after you remove the second battle.
- **Revert edits** restores the whole document to its last save or initial state. Studio checks for external edits before writing. If the file changed on disk, reopen it.
- **Build package** saves the current project first. Click **Open folder**. Look for three archives — `local.svs.extender` 1.0.0, `local.svs.creatures` 1.3.0 and `local.svs.editor.encounter` 1.10.0. The last contains `creature.json` for a single battle or `encounters.json` and a separate record per battle for a collection.
- On the **Mods** tab, import the missing dependencies and the encounter package. All encounter projects share one package ID. To install battles side by side, build them in one document. To roll back, disable the encounter package and apply your profile. Keep any dependencies used by other mods.

You can verify the export without starting the game. A separate [spawn check](world-battle.md) lets you observe the encounter on the test client.
