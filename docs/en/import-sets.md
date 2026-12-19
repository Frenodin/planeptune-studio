# Equipment and fitting across games

There are two ways to change an outfit. Use the drop-down lists at the top for items in the selected character’s own table. To borrow a part from another character or game, add it to fitting and choose a target model in the file browser.

## Equip the selected character

1. In [Game Maker R:Evolution](import-game-maker.md), choose **#6 · Uni → Base**.
2. Locate **Outfit**, **Accessory** and **Weapon**. Choose Mystic Black `#300601`, Black Circle `#400006` and Smart Rifle `#200602`.
3. Open **Model · 3D**. Check the rifle against the hand and inspect the accessory. For comparison, return to the lists, switch to Heavy Rifle `#200603` and reopen the model.
4. To transfer those choices, keep the base form selected and click **To hero wizard**.

These lists are available for compatible base forms in Re;Birth1–3, VII, Sega Hard Girls, Game Maker and Riders. Options depend on the owner and available files. Switching away from a form and back resets the choices to **Default**. This mode can show standard equipment in 3D. Select the desired variant explicitly to include it in the draft.

## Fit Uni’s weapon and accessory to Nepgear

This exercise requires Re;Birth2 and Re;Birth3. Keep the import window open as you change sources.

1. In **Re;Birth2**, enter `model/weapon/103/r_weapon.ism2`. Select entry `#3868` in `data/GAME200001.pac`. Click **Add to fitting**. If a menu appears, choose Heavy Revolver `#1124`.
2. Find `model/accessory/151/head.ism2` in `data/GAME200000.pac`, entry `#710`. Click **Add to fitting** and choose Black Circle `#2154`. Check both labels in the fitting bar.
3. Switch to **Re;Birth3**. Find `model/chara/041/002.ism2`. Choose Nepgear `#6` with Sailor Uniform `#1947` as the target.
4. Click **Try on in 3D**. Under **Show**, compare **Fitted** and **Original**. Nepgear originally has White D-Clips and Beam Saber. In the geometry check, the original had 13,457 vertices and the two replacements produced 14,748.
5. Return to the target row. Click **Send outfit to wizard** and confirm the character, form and variant if several targets are offered. Check **Saved outfit** in the wizard. Continue to [save and export the hero](import-heroes.md).

The top **To hero wizard** command uses the selected character profile and its options. **Send outfit to wizard** builds the highlighted target with the pinned parts. This route sends the fitting separately from the combat clip and growth options in the top panel.

## How fitting works

| Part | Requirement |
|---|---|
| Weapon | A separate part with a single attachment and a compatible left or right hand |
| Accessory | A compatible head attachment for a single-bone part |
| Outfit | A compatible base outfit from the first seven PC sources. Body joints, rig family and rest pose must match closely |
| HDD part, face, hair | These can belong to the assembled form but have no separate fitting slot |

Fitting holds up to three parts, one of each kind. Adding a part replaces the previous one of that kind. **Clear all** empties the selection. Pinned parts remain available while you switch games in the same window. **Try on in 3D** becomes available on linked body or outfit rows.

Outfit fitting distinguishes Unity models from the other rigs. Even within a family, it checks the neck, hips, hands and weighted bones. If the rest pose does not fit, try the same character from another edition. For attachment errors, start with a single part. For weapons, inspect the side and position in the palm. A successful rest pose check cannot confirm the grip in every animation frame.

Fitting transfers visible parts. It creates no prices, damage values or inventory records. The project keeps the outfit description linked to the assembled form. Replacing the model in the wizard changes that link. To rebuild the same set, use the original games and variants.
