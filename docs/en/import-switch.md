# Neptunia Sisters VS Sisters · Switch

SvS on Switch is a separate source for a PC mod. The settings label mentions NSZ, and the check also accepts a prepared RomFS folder for base version v0. Search by Unity bundle name to compare Rom’s forms.

## Select the source folder

In [settings](import-start.md), choose **Neptunia Sisters VS Sisters · Switch · NSZ**. There are two supported options.

- A RomFS root must contain `Data/StreamingAssets/aa/Switch/database_object_assets_all.bundle`. Reading also requires character bundles and `interfacecharastatus_assets_all.bundle`. Studio checks the data against the v0 base release. Individual profiles may be missing in an incomplete set.
- For a supported NSZ copy, select a folder with one matching `*0100A9001C042000*.nsz` file directly inside it or one level down. The filename check is the first step. Studio then checks the actual edition when reading it.

[Unlimited](import-unlimited.md) uses a separate settings entry. Paths such as `chara_c0100__qual_low` belong to that other naming scheme.

## Compare Rom’s forms

1. Select `#7`. Search for the two bundles below in turn. In the tested index these are entries `#312` and `#313`. Numbering can differ in a RomFS folder.
2. Click **Model · 3D** and check both forms. The index lists each entire bundle. For [motion](import-motion.md), Studio reads clips with a numeric prefix inside the corresponding model bundle.
3. To transfer [stats and growth](import-combat.md), enable the checkbox before configuring the move set. Profiles `#1`–`#8` offer this feature. Maho `#11` offers two models without the growth checkbox.

| Form | Bundle name |
|---|---|
| Base | `chara_quality_low_c0700_assets_all.bundle` |
| HDD | `chara_quality_low_c0710_assets_all.bundle` |

## Check a map and a movie scene

Enter `low_map_1500_010_finalizescene_scenes_all.bundle` and choose [Whole map](import-maps.md). Sections `010`, `020`, `030` and `040` are available. The similarly named `locator_assets_all` bundle serves object placement. Begin import from the scene bundle.

In [Audio and video](import-media.md), look for `EV00040190_EN.usm` in `MOVIE.CPK`. Use `EVENT.CPK` to locate voice lines. The media browser lists individual entries inside archives, so it can have more rows than the bundle list.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 12 profiles and 21 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert, `#5` Nepgear, `#6` Uni, `#7` Rom, `#8` Ram, `#11` Maho |
| Base | `#9` Shanghai Alice, `#10` Higurashi, `#12` Anri |
