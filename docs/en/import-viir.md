# Megadimension Neptunia VIIR · PC

Build Neptune in three forms, try an outfit and weapon, check a motion and open a dungeon with its spawn markers. [Megadimension VII](import-vii.md) has its own profile. The two games use different archives and resource IDs.

## Connect a VIIR installation

Open [Import from other games](import-start.md), select **Megadimension Neptunia VIIR** and point to the folder containing `resource/masterWin64` and `resource/finalizedWin64`. Refresh the catalog after adding content to `resource/DLC`. Studio reads the archives in place.

The tested installation has 192,975 entries, including 30,452 images inside CL3 files. In `055/MODEL/CHARA/C001/C001.mdlx#1`, `055` is the archive number and `#1` is the entry within it. Search for `C001/C001.mdlx` to locate the file.

## Assemble Neptune in three forms

1. Open `055/MODEL/CHARA/C001/C001.mdlx#1` in 3D. Find Neptune and her base form `C001` in the [character list](import-heroes.md).
2. Pick outfit `5001`, sword `2001` and hair clips `7001`. Rotate the model to check the grip and both clips. For a two-piece weapon, try `2801` on IF.
3. Switch to HDD `C301`, then NEXT `C303`. Check the form name and the model each time. Return to the form you want to configure and verify the gear before continuing to the wizard.
4. On the base form, try `00180-001-001_WATCH` from `055/MOTION/C001/00180_001_WATCH.mpk#180`. This motion has 120 frames at 30 fps. Select pose 1 and enable facial animation. Clips longer than a minute appear as consecutive segments.

| Profiles | Forms |
|---|---|
| 1 Neptune, 2 Noire, 3 Blanc, 4 Vert | Base, HDD and NEXT |
| 5 Nepgear, 6 Uni, 7 Rom, 8 Ram, 11 Uzume Tennouboshi | Base and HDD |
| 9 IF, 10 Compa, 12 Adult Neptune | Base |
| 13 S-Sha, 14 B-Sha, 15 C-Sha, 16 K-Sha | Base and armoured. Both share a skeleton and motion list |

For three characters with dedicated VR jaw rigs, facial animation uses their second original face with a 2D speech atlas. Accessory `8102` has two source entries for the same characters. The picker uses the first, `A1202`. You can inspect both `A1202` and `A1207` in the catalog.

## Check a material and its lighting

Choose **Image** for `055/MODEL/CHARA/C001/TEXTURE/001/body_c.tex#470`. This BC1 colour map has 12 levels. Compare 2048 × 2048 at level 0 and 1 × 1 at level 11. Smaller copies are used as the camera moves away.

For reflections, find `057/1d41193b-fc397bb3.tex#2`. The image has six 32 × 32 faces. It opens on +X. Switch faces to see the light from another direction. For a large image try `056/1fe193ac-fc397bb3.tex#7213` at 8192 × 4096.

## Open a dungeon and a VR room

1. Select `057/MODEL/MAP/0100/001/collision.cms#1` and click **Whole map**. Save the [map project](import-maps.md) in a new folder. Its five sections contain 53 objects including repeated props.
2. Switch between visible geometry, the walking surface and camera barriers. Select `057/751f9af4-add2e39f.csh#4` and click **View data** to inspect the first section's original placements.
3. Compare `058/MODEL/ROOM/0100/001/collision.cms#1`. The room shares its ground surface with the camera. Lower-detail versions are in `MODEL_L` in archives `061` and `062`.
4. Assign enemies and rewards using SvS IDs. Check each imported trigger's condition and commands. If its original logic cannot run in SvS, the command list starts empty.

## Find an item, script or sound

- `063/DATABASE/EN/DbItem.gbin#5704` opens with 1,886 rows. Compare the character records in `063/DATABASE/EN/DbCharaPlayer.gbin#5709` with sockets in `063/DATABASE/EN/Attachments.gbin#5700`.
- Inspect [scene commands](import-data.md) in `063/SCRIPT/4bedfba8/main.cl3#19`. Files ending in `.lip` and `.envelope` contain speech timing and amplitude. Files ending in `.nodes` describe the camera rig.
- In the [media library](import-media.md), look up `051/CL3/00358/003/TechnologyUp_SE.acb` and play its first entry, about 2.54 seconds long. Try `BGM00.xwb` for music and `game_op.usm` for video. Unnamed cues keep their AWB numbers.

## What was checked

The editor read 90,251 images and 11,000 models. Checks covered 33 forms, 1,522 individual gear choices and 6,082 source clips. Splitting long motions produced 6,277 segments. Both forms of a Gold Third character can use the same segment.

Map checks covered 25 dungeons and one VR room at two detail levels, for a total of 52 projects and 230 sections. Models and motions were checked in Studio. These checks do not cover VIIR script execution or combat in SvS.
