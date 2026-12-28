# Tables, commands, nodes and expressions

**View data**, **View nodes** or **View expressions** on the right opens a recognised record in a read-only viewer. Use it to trace a quest target, find the file behind a skill or see what a bundle contains when it has no mesh.

## Follow a skill name to its script

1. In [Re;Birth2](import-rebirth2.md), look up `351710/data/SYSTEM00000.pac#63`, the file `database/stskill.gbin`. Click **View data**.
2. Enter `#7` or `Blue Sonic`. The tested table has 1,488 rows before filtering. Entry `#7` shows the paired value `#107` and a link to `skill/06107/main.cl3`.
3. Click the button with the arrow and path. The browser moves to `351710/data/GAME200001.pac#4477`. Open the data again.
4. The tested script contains 2,221 commands. Clear the search field and choose `CALL` from the type dropdown to see 272 commands. Select `OP` to see the other 1,949. Typing `CALL` into text search returns no rows in this file. The **Opcode** column holds a command code, so several rows can share a value. The address distinguishes them.

When reading CL3, Studio looks for a `main.DAT` entry point. For VII it also recognises names prefixed with the five-digit folder number and the shared `99999_main.DAT`. STCM2 commands show arguments, offsets and available strings. Viewing them does not execute the script or create an SvS skill.

## Check a quest target

In the same game, open `database/stquest.gbin` in `data/SYSTEM00000.pac`, entry `#50`. Enter `#7`. For Her Sake shows target `#111` and quantity 3 at `+012`. Follow the link to `database/stcharamonster.gbin` and search for `#111` there.

The arrow takes you to the table file. Enter the target row number separately. Item quests can link to `database/stitem.gbin`. If the file cannot be identified uniquely, the viewer shows a warning and the path. A match in the same archive takes priority, followed by the base game.

## Read the fields

- **All types** removes the record type filter. Other options can include skills, EXE, quests, commands, nodes and materials.
- `#7` matches an exact key. `7` can also match part of a key, address, text or linked path. To locate a position, enter the displayed address, such as `0x0001E0`.
- `+NNN` is the offset within a row. `T` followed by a number is the field type in the source schema. Generic tables can use a zero-based row number as the key. Certain Re;Birth2 tables have explicit game ID support.
- GBIN and GSTR readers check the header, byte order and field layout. In Re;Birth2, special handling covers 240-byte skill rows, 204-byte quests, 292-byte items and 1,288-byte enemies.

General GBIN and GSTR reading, plus DAT and `main.cl3` files under script and skill paths, is available for the three Re;Birth games, VII, Sega Hard Girls, mk2, Victory and ReVerse. Another layout with the same extension may be unsupported.

## Inspect MA layers and SSA animation

In a build from `main`, open [Re;Birth2](import-rebirth2.md) and switch to the file list.

1. Search for `.ma` and click **MA layers**. To inspect the contents, return to the entry and click **View data**.
2. If the table includes an **MA track** row, select it and click **Open tracks**. Compare the first and last frames. The preview uses 30 frames per second. The original timing may differ.
3. Static layers may have no tracks. To check animation, search for `.ssa` and select **SSA animation**. In the track viewer, select a frame and open it with **SSA frame**.

The layer preview needs its linked images. If you see only data, check whether those images are available from the same edition.

## When a file opens as data instead of 3D

| Source and search text | What to check |
|---|---|
| [Hyperdevotion Noire](import-noire.md) · `camera_cam04.mdl` | Six camera nodes in the tested file. Select a row and inspect its parent and initial coordinates |
| [Virtual Stars](import-virtual-stars.md) · `001/2597b2c3-fa61c1d7.mdl#16` | 52 camera and effect nodes. Their names help identify a cryptically named file |
| [Unlimited](import-unlimited.md) · `chara_c0300__qual_high_assets_all.bundle` | 26 expression rows. Compare with `chara_c0300__qual_low_assets_all.bundle`, which contains the body |
| [Unlimited](import-unlimited.md) · `chara_c5517__qual_high_assets_all.bundle` | Five entries with nodes and a collider |
| [Re;Birth3](import-rebirth3.md) and [ReVerse](import-reverse.md) | Some ISM2 map fragments contain nodes and materials without a standalone mesh |

For Unity bundles without geometry, search by name or `#ID`. The offset column is hidden. Expression tables show names and weights. [Motion and expressions](import-motion.md) covers transferring a facial pose.
