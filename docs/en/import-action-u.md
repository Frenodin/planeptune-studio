# Hyperdimension Neptunia U: Action Unleashed · PC

Action Unleashed keeps bodies, hair, weapons and motion in separate CAT containers. Use Dengekiko to check how files from four directories form one character.

## Connect the game

In [settings](import-start.md), choose the folder with `Neptunia.exe`. At this level Studio must find `Fnames/CharaP.fnm`, `cos/n00c00.cat` and `ui/action/act_face_g00.gxt`. [MegaTagmension](import-megatag.md) stores similar containers at a different directory level.

## Find Dengekiko’s set

1. Select `#8`. In the [browser](import-browser.md), open `body.tmd0#0` from `cos/n08c00.cat`. The suffix `#0` here identifies an entry inside the container. Separately, the first roster ID `#0` refers to Neptune.
2. Find `chara/n08h00.cat/head.tmd0#0` and `chara/n08h00.cat/hair.tmd0#1`. For the weapon, look for `weapon/wep00_n08.cat/data#0`. Click **Model · 3D** to inspect the assembled character.
3. Switch to HDD. Corresponding part names contain `g08`. Compare the [motion](import-motion.md) lists for `motion/n08_mot.cat` and `motion/g08_mot.cat`. Check clip `032` on both forms.
4. If one arm rotates incorrectly after transfer, inspect the [bone map](import-bones.md) for that form.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `cos/n08c00.cat/body.tmd0#0` | 32 | `032` · 111 · 60 |
| HDD | `cos/g08c00.cat/body.tmd0#0` | 32 | `032` · 111 · 60 |

## Open an arena and a movie

The `bg/bg00_00.cat` container has several `data` entries. Choose `bg/bg00_00.cat/data#0` and click [Whole map](import-maps.md). The sample project assembled four objects in one section, `00`.

In [Audio and video](import-media.md), look for `Opening.wmv`. For an English WWB sound, try ID `ActionU/sound/en/n03en.wwb#178`. This is a separate audio example. Listen to confirm its role.

## Find an enemy motion by attack name

1. Return to **All files** and find `enemy0/en00_mot.cat/9#1` (entry 1737 in the tested copy). Click **View data**. The table has its own search box. Enter `en00_atk_01` and select the **Motion** row.
2. Click **Open tracks**. This takes you to `enemy0/en00_mot.cat/2#5` (1735). The clip has 111 frames and 14 channels. Click the graph to inspect the values at the moment of impact.
3. Click **On model** to watch the enemy move. To check a character’s hair and body together, find `motion/n00_mot.cat/2#0` (6984) in the browser and click **Motion tracks**. Studio synchronizes body and hair tracks when their names and durations match.

The [data viewer](import-data.md) also lists attack commands, speed, event times and sound names. A number inside a command may refer to a slot in a list. Follow the named motion row to reach the clip. Camera tracks let you inspect the camera position and target on the graph.

## Compare a portrait and its motion

1. Open `adv/g00/g00_00.cat/9#0` with **Image**. **Image 1** shows the assembled portrait and **Image 2** shows the full sheet of parts. Subsequent images show individual regions of that sheet, including transparent ones.
2. Select `adv/g00/g00_00.cat/9#2`, click **Portrait motion**, then **Pause**. Move the slider to `1 / 34`, `18 / 34` and `34 / 34`. Select `9#3` in **Motions**. This clip has 45 frames.
3. Return to the browser and open **Motion tracks** for the same entry. The graph includes channels that have no matching mesh in the portrait viewer.

Fifteen portraits have 38 motions between them. The viewer reproduces vertex movement and layer opacity. Gaze, head rotation, mouth movement and lighting can differ from the game. Seven clips have some channels without a matching mesh.

## Inspect effects, fonts and sounds

| Find in the browser | What to do |
|---|---|
| `ui/adveff_ui.cat/6#2` · 8801 | Choose **Motion tracks → On model**. Watch both motion and opacity change over the 121 frames of `K_EFF_02_ON`. |
| `sfx/effect_act.cat/9#145` · 7944 | Click **View in 3D**. The `emd_change04` effect has 12 layers. Open **Motion tracks** for `sfx/effect_act.cat/9#0` in the same archive. The horizontal axis runs from 0 to 100% of the effect’s duration. |
| `font/main_font.cat/9#2` · 2466 | Click **View data**, enter `#1200` in the table search and choose **Glyph → Open glyph**. The cell measures 128 × 128. Use the same steps in `font/main_font.cat/9#3` to inspect 29 button icons. |
| `sound/en/n03en.wsb` · 8441 | Click **View data** to check sound names. Click **Show in media library** to listen to a track in the paired WWB bank. All 28 sounds in `sound/se_common.wsb` are stored inside the WSB itself. |

To inspect the arena, choose `bg/bg00_00.cat/9#0` (148). Click **View data** for grid properties, then **Whole map** to see placements on the map. Different mission actions can share the same coordinates.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 20 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#0` Neptune, `#1` Noire, `#2` Blanc, `#3` Vert, `#4` Nepgear, `#5` Uni, `#6` Rom, `#7` Ram, `#8` Dengekiko, `#9` Famitsu |
