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

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 20 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#0` Neptune, `#1` Noire, `#2` Blanc, `#3` Vert, `#4` Nepgear, `#5` Uni, `#6` Rom, `#7` Ram, `#8` Dengekiko, `#9` Famitsu |
