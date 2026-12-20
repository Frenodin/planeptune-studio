# Hyperdimension Neptunia (2010) · PS3

The PS3 edition with code `BLUS30701` stores models and motion in PSSG files. Use Gust to locate a texture separately from a model. [Re;Birth1 on PC](import-rebirth1.md) needs a different source profile.

## Check the disc folder

In [settings](import-start.md), select `PS3_GAME` containing `PARAM.SFO` or its parent. You can also choose a directory with a single game subfolder containing `PS3_GAME`. If other games are present, choose the specific folder.

The path check looks for the code in `PARAM.SFO` and the archive `USRDIR/contents/obj_chara.cpk`. When reading the disc, Studio checks the full CPK set. The expected archive names in `USRDIR/contents` are `data`, `dungeon`, `effect`, `event`, `graphic`, `interface`, `movie`, `object`, `obj_chara`, `script`, `se`, `sound` and `system`.

## Read Gust’s PSSG

1. Select `#7`. Enter `3D/Unit/0007/`. Alongside `Model.PSSG` are variants with numeric suffixes and `Tex.PSSG#1658`. Start with the row below.
2. Click **Model · 3D**. Gust has a base form. For comparison with a character who has HDD, select Vert `#2`.
3. Return to Gust and try [clips](import-motion.md) `01` and `42`. Studio reads these from animation channels in the model itself. It transfers supported rotation tracks with a root. For rotation issues, check the [bone map](import-bones.md).

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `3D/Unit/0007/Model.PSSG#1654` | 59 | `42` · 20 · 24 |

## Maps, motion and graphics in CPK archives

In the [browser](import-browser.md), pick the archive under **Sources**. Numbers can repeat across CPK files. Check the archive and the full path.

### Find 28 rooms, a room variant and a voice line

1. In `object.cpk`, open `3D/Dungeon/0100/0001/Model01.PSSG#209` and click [Whole map](import-maps.md). The tested copy has 28 rooms numbered `0001` through `0025`, plus `0101`, `0102` and `0200`.
2. In room `0001`, select **Map objects** and click **View section in 3D**. Compare the result with **World collision**. The boundaries come from `3D/Dungeon/0100/0001/Collision.PSSG#208`.
3. Compare `0005` and the extra section `10005`. These are two versions of one room, so the list contains 29 rows. The second version uses the geometry from `newModel01.PSSG#228`. Both `newModel02.PSSG#229` and `newModel03.PSSG#230` contain indices without vertex coordinates. Click **View data** to inspect them.

In [Audio and video](import-media.md), find `radio/20010101.ahx`. Listen and check the imported extension. AHX stays in its original format. For a movie container example, find `logo_if.sfd`.

### Follow a marker to a character motion

1. Select `obj_chara.cpk`. Enter `3D/Unit/0002/input.mhf#1573` and click **View data**.
2. Select the **Clip marker** type. Enter `#35` in the table search and select the row marked `13 f`. The number 35 identifies the clip and 13 gives the event frame.
3. Click **Open tracks**. This opens clip `35` from `3D/Unit/0002/model.PSSG#1575` with 307 channels. Select a channel, click the graph and choose **On model**.
4. For comparison, open **Motion tracks** on `3D/Unit/0001/Model.PSSG#1559`. The **Clip** list has 65 entries. In `00`, the body moves and the eye and mouth positions shift on the texture.

In these tables, 564 markers link to clips. Another 119 rows of type **Unmatched marker** retain the event time and parameters. If the heading shows `≠`, follow the arrow to compare both versions. In `3D/Unit/0026/input.mhf#1693`, the event is on frame 30 of clip `05`. In `input.txt#1694` it is on frame 1 of clip `04`.

### Find the original texture for an accessory

1. In `obj_chara.cpk`, select `3D/Attachment/1003_31/Hip/Model01.dae#1228` and click **View in 3D**. Studio reads the accessory directly from the DAE. Its two surfaces have 108 and 692 triangles.
2. Return to the file and click **View data**. In the `DAE_IMAGE` row named `hip_sh_c`, check the `file` and `texture` fields. Follow the arrow to `3D/Attachment/1003_31/Hip/Tex001.PSSG#1234` and click **Image**. Of the three images, select **Image 2** for the 256 × 256 `hip_sh_c` texture. **Image 3** shows the 512 × 512 `hip_c` texture.
3. Try two more names in `obj_chara.cpk`. The extensionless file `3D/Unit/0024/model#1685` has eight clips. The file `3D/Unit/0410/model.PSSG.gz#2035` offers `00` and `48`. Click **Motion tracks** for either file.

### Open an embedded model, image or dungeon guide

When switching archives, select the new archive under **Sources** first. For embedded files, use the search box in the [data viewer](import-data.md).

| Archive and path | What to select |
|---|---|
| `object.cpk` · `3D/Battle/0200/Object/main.DAT#43` | Click **View data**, select **PSSG model**, find `#96` and click **Open 3D**. This is `MAP_OBJECT_A`. To inspect its texture, find **PSSG texture** with ID `#96.0` and click **Open image**. The original embedded image measures 16 × 16. |
| `dungeon.cpk` · `Script/Battle/001/main.CL3#0` | In the data viewer, select **PSSG texture**, find `#1.0` and open the `Slash2D.PP2D` image. Script commands are read-only. |
| `event.cpk` · `mp/000100/face.mpb#243` | Click **Image**. **Image 1** shows the 700 × 700 portrait. **Image 2** shows the 1,024 × 1,024 sheet of parts. Subsequent images show individual pieces. |
| `object.cpk` · `3D/World/0002/.mayaSwatches/model_ty.mb.swatches#1842` | In the **Image** window, switch between four 128 × 128 material samples. |
| `object.cpk` · `3D/Dungeon/Guide/0001/Tex.PSSG#1707` | Click **Whole map** to inspect the dungeon guide. |

For the world map, select `3D/World/0001/Locator.PSSG#1838` in `object.cpk` and click **Whole map**. Section `999` assembles areas in the inferred order of markers A, B and so on. Check each area against its individual model in the original coordinates.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 8 profiles and 12 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Vert, `#3` Noire, `#4` Blanc |
| Base | `#5` Compa, `#6` IF, `#7` Gust, `#8` Nisa |

## Why the Gust entry looks like Noire

Compare `#3` and `#7` in base form at the same rotation. In the tested `BLUS30701` copy the second model resembles Noire without her weapon. A similar pair is `#4` and `#8`. Both the character table and the Studio labels show distinct names.

| Entries | Textures in `obj_chara.cpk` | File check |
|---|---|---|
| Noire / Gust | `0003/Tex.PSSG#1598` and `0007/Tex.PSSG#1658` | Identical bytes. Models `#1593` and `#1654` differ. |
| Blanc / Nisa | `0004/Tex.PSSG#1617` and `0008/Tex.PSSG#1671` | Identical textures. Models `#1612` and `#1667` differ. |

The paths in the table start with `3D/Unit/`. Check your own copy before sending a character to the wizard. For a separate comparison, select IF `#6`, open `3D/Unit/0006/Model.PSSG#1642` and check `Tex.PSSG#1647`. The name alone cannot establish appearance or the presence of extra assets in a different edition.
