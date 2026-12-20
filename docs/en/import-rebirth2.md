# Hyperdimension Neptunia Re;Birth2: Sisters Generation · PC

Re;Birth2 lets you follow a single character from the item table to a movement and voice line. Uni's base and HDD models live in different folders, while the same entry number can occur in several archives.

## Connect the game

In [settings](import-start.md), select the folder with `Steam_appid.txt` containing `351710` and `data/GAME200000.pac`. Keep the original directories under `DLC` for add-on items. The steps below work with base resources.

## Find Uni’s equipment

1. Select `#8`. The base form uses `model/chara/051/002.ism2` and HDD uses `model/chara/310/002.ism2`. Paste the full IDs into the browser one at a time.
2. Compare the [models](import-models.md) with the raw file. The base set includes Mystique Black, Black Circle and Rifle. HDD adds the Cradle parts.
3. In [Items](import-items.md), look up `#1124` and compare the weapon path with `#1123`. Set Heavy Revolver in [equipment](import-sets.md) to carry your selection forward.
4. Select the base form and [clip](import-motion.md) `103`. In 3D, check the rifle's movement relative to the hand. Return to **SvS** if you only want the appearance.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `351710/data/GAME200000.pac#2694` | 45 | `103` · 20 · 30 |
| HDD | `351710/data/GAME200000.pac#9751` | 42 | `201` · 120 · 30 |

## Check related data

- Find Blue Sonic in the [skill table](import-data.md) and compare the row number with `skill/06107/main.cl3`. A command in the archive does not add a skill to the new character.
- For [Uni’s audio tracks](import-media.md), open `model/chara/051/sound/004.acb` in the regular list. For music and other long recordings, switch to **Audio and video**.
- For a [map](import-maps.md), use `model/dungeon/map/0200/001/col_ground.ism2`. It has four sections, `001`, `002`, `004` and `005`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 22 profiles and 30 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#15` Cyberconnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken, `#19` Histoire, `#20` Red, `#21` Cave, `#22` 5pb., `#23` Kei Jinguji, `#24` Mina Nishizawa, `#25` Chika Hakozaki |

## Trace quest 7 from the enemy to the reward

Use a build from `main` to inspect the condition and reward in the source tables. Start with **All categories** and choose **Base game** if the scope filter is available.

1. Search for `351710/data/SYSTEM00000.pac#50`. Confirm that the row points to `database/stquest.gbin`. Click **View data**. This table has 183 records.
2. Type `#7` in the search box inside the table. The remaining quest is **For Her Sake**. It asks you to defeat three **Fungus** enemies (ID 111) and awards one **Lucky Band** (ID 1826).
3. Click **→ database/stcharamonster.gbin** above the fields. Open the enemy table and search for `#111`. Confirm that the name is Fungus.
4. Return to the file catalog. Search for `351710/data/SYSTEM00000.pac#45` and open `database/stitem.gbin`. Look up `#1826` among the 2,174 entries. The Lucky Band description tells you which stat the item increases.

If you see 50 where you expected quest 7, check which search box you used. The file inside an archive and the record inside a table have separate IDs. Both tables open read-only. To build your own quest for Sisters VS Sisters, select the target game’s enemy and reward in the [quest editor](story-quests.md).

## Inspect a motion in a CL3 archive

1. Search the file catalog for `model/chara/005/motion/001.cl3`. Select entry 1277 in `data/GAME200000.pac` and click **Motion tracks**. This command is available in builds from `main`.
2. Check the header. The clip has 99 tracks and 495 channels. It runs at 30 fps for about 5.33 seconds. One track can carry several channels, including rotation around each axis.
3. Select a channel whose value changes. Click **Play**, then **Pause** and drag the slider. Expand **Keys and control points** to match the original values to the graph.
4. Compare this clip with `model/chara/353/motion/002.cl3`. That motion has one track, five channels and lasts just 0.083 seconds at 24 fps. Dragging the slider makes it easier to inspect the short clip.

The script `event/script/0001/main.cl3` has the same extension. Click **View data**. You should see 1,484 commands and two global records. Searching for `#1551` returns 263 uses of that opcode. For an example with spoken lines, open `event/script/0004/main.cl3` and filter by **Dialogue**. This scene has 56 lines. Opening the file never runs the script.
