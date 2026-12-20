# Hyperdimension Neptunia Re;Birth2: Sisters Generation · PC

Re;Birth2 lets you follow a single character from the item table to a movement and voice line. Uni's base and HDD models live in different folders, while the same entry number can occur in several archives.

## Connect the game

In [settings](import-start.md), select the folder with `Steam_appid.txt` containing `351710` and `data/GAME200000.pac`. Keep the original directories under `DLC` for add-on items. Exercises that use an add-on give its package number.

## Find Uni’s equipment

1. Choose **Select character… → #8 · Uni → Base**. This form uses `model/chara/051/002.ism2` and HDD uses `model/chara/310/002.ism2`. To inspect a specific file, paste its full ID from the table into the [browser search box](import-browser.md).
2. Click **Model · 3D**. The original set includes Mystique Black `#1908`, Black Circle `#2154` and Rifle `#1123`. HDD adds the Cradle parts.
3. In [Items](import-items.md), compare Rifle with Heavy Revolver `#1124`. The weapon folder changes from `model/weapon/101/` to `model/weapon/103/`. Close the item viewer and choose Heavy Revolver under **Weapon** on the base form.
4. Select **Motion → 103** and click **▶ Preview**. To check [how the hand holds the weapon](import-motion.md), pause the clip and step through a few frames with the arrows. Set **Motion** back to **SvS** if you only want the appearance.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `351710/data/GAME200000.pac#2694` | 45 | `103` · 20 · 30 |
| HDD | `351710/data/GAME200000.pac#9751` | 42 | `201` · 120 · 30 |

If you found the clip first, enter `351710/data/GAME200000.pac#2718`. The file `model/chara/051/motion/103.cl3` offers two useful commands. **Motion tracks** shows all 119 source tracks and 595 channels. **Find skeleton** selects Uni and her base form. Click **▶ Preview** and open **Tracks**. Automatic bone mapping produced 50 tracks and 20 frames on the model.

## Check related data

- Find Blue Sonic in the [skill table](import-data.md) and compare the row number with `skill/06107/main.cl3`. A command in the archive does not add a skill to the new character.
- For [Uni’s audio tracks](import-media.md), open `model/chara/051/sound/004.acb` in the regular list. For music and other long recordings, switch to **Audio and video**.
- For a [map](import-maps.md), use `model/dungeon/map/0200/001/col_ground.ism2`. Click **Whole map** to collect 47 objects across four sections, `001`, `002`, `004` and `005`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 22 profiles and 30 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#15` Cyberconnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken, `#19` Histoire, `#20` Red, `#21` Cave, `#22` 5pb., `#23` Kei Jinguji, `#24` Mina Nishizawa, `#25` Chika Hakozaki |

## Trace quest 7 from the enemy to the reward

Start with **All categories** and choose **Base game** if the scope filter is available.

1. Search for `351710/data/SYSTEM00000.pac#50`. Confirm that the row points to `database/stquest.gbin`. Click **View data**. This table has 183 records.
2. Type `#7` in the search box inside the table. The remaining quest is **For Her Sake**. It asks you to defeat three **Fungus** enemies (ID 111) and awards one **Lucky Band** (ID 1826).
3. Click **→ database/stcharamonster.gbin** above the fields. Open the enemy table and search for `#111`. Confirm that the name is Fungus.
4. Return to the file catalog. Search for `351710/data/SYSTEM00000.pac#45` and open `database/stitem.gbin`. Look up `#1826` among the 2,174 entries. The Lucky Band description tells you which stat the item increases.

If you see 50 where you expected quest 7, check which search box you used. The file inside an archive and the record inside a table have separate IDs. Both tables open read-only. To build your own quest for Sisters VS Sisters, select the target game’s enemy and reward in the [quest editor](story-quests.md).

## Inspect a motion in a CL3 archive

1. Search the file catalog for `model/chara/005/motion/001.cl3`. Select entry 1277 in `data/GAME200000.pac` and click **Motion tracks**.
2. Check the header. The clip has 99 tracks and 495 channels. It runs at 30 fps for about 5.33 seconds. One track can carry several channels, including rotation around each axis.
3. Select a channel whose value changes. Click **Play**, then **Pause** and drag the slider. Expand **Keys and control points** to match the original values to the graph.
4. Compare this clip with `model/chara/353/motion/002.cl3`. That motion has one track, five channels and lasts just 0.083 seconds at 24 fps. Dragging the slider makes it easier to inspect the short clip.

The script `event/script/0001/main.cl3` has the same extension. Click **View data**. You should see 1,484 commands and two global records. Searching for `#1551` returns 263 uses of that opcode. For an example with spoken lines, open `event/script/0004/main.cl3` and filter by **Dialogue**. This scene has 56 lines. Opening the file never runs the script.

## Find a portrait and a nested texture

1. Open `351710/data/SYSTEM00000.pac#46`, the table `database/stmotionportrait.gbin`. It has 879 rows. Searching for `#1` inside the table leaves 31 rows. One portrait has several expressions, so also check the expression number on the right.
2. If you have the `NRB2DLC000000013` add-on, choose **DLC**. Find `skill/43101/main.cl3`, entry `#408` in this archive, and click **View data**.
3. Choose **CL3 entry** in the type list and enter `nep_syougeki_tex.tid`. Select the row and click **Open image**. The embedded texture is 64 × 64. It lives inside the skill archive, so search for its name in the second window.

## Find the Guard Break crystal and lettering

In 0.1 Beta.2 you can open individual parts of this effect. Choose **Base game → All categories** in the [browser](import-browser.md). All three files below are under `battle/parts/cguardbreak/_main/`.

1. Paste `351710/data/GAME00000.pac#22` and click **View data**. The `main.cwd` file has 15 objects and 123 keys. Select type `CW_FILE` and enter `#0`. Click the arrow pointing to `znp_ba_crystal.mgp2`. The browser selects entry 29.
2. Click **View in 3D** to rotate the crystal. Return to its row and click **View data**. The model contains 18 source points and 64 triangles. Select **Surface**. Both rows lead to the same image, `znp_ba_crystal.tid` at entry 30.
3. Click **View data** for `351710/data/GAME00000.pac#25`, the file `r2np_sy_guardbreak_02.ti`. Select **Sprite**, enter `#9` and click **Open image**. The region starts at X = 512 even though the texture is only 128 pixels wide. The image repeats horizontally, so you see one complete 128 × 64 tile.

## Open thumbnails, a sound and add-on files

- Click **View data** for `351710/data/GAME00001.pac#538`. In `picture/chara/trans/thumbs.db` select **Thumbnail → #7 → Open image**. This is the eighth PNG, measuring 256 × 256. The `world/cursor/thumbs.db` file at entry 926 in the same archive holds two thumbnails.
- Open `wavnamelist.dat` at `351710/data/SYSTEM00000.pac#210`. Search for `CURSOR` and select the row with track `#1723`. Click **Show in media library**. The sound is in `data/SOUND_S.xwb` and its position in the name table is 0.
- For `NRB2DLC000000017` switch to **DLC**. Click **View data** for `event/script/9001/eventbattle.h`. Enter `#H` and click the arrow to the adjacent `main.cl3`. The header has 72 lines including blank ones. Package `NRB2DLC000000005` also contains `sce_sys/param.sfo.backup`. Its six fields include `CATEGORY` with the value `ac`. Reading this backup leaves the original files unchanged.
