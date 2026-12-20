# Try on Sisters VS Sisters equipment

Check how blue serval ears fit Uni and how her rifle changes in HDD. The fitting panel lets you swap visible parts, rotate the model and inspect attachments in motion. Selections stay in the viewer and do not grant any items.

## Assemble Uni’s outfit

1. Open [Uni’s card #6](hero-cards.md) → **View in 3D** → **Try on**. Wait for the default outfit to load. Choose the normal form from **Character form**.
2. Under **Costume**, check Mystic Black #300601. This is Uni’s starting costume. **Try on item** is disabled if she is already wearing it.
3. Switch to **Weapon**. Enter `200602`, select Smart Rifle and click **Try on item**. You can also double-click the row or press `Enter` in the list.
4. Under **Accessory**, find `400018`, Serval Ears - Blue. Try them on and inspect the side view. Left-drag and scroll work as in the [standard viewer](hero-viewer.md).
5. Hover over the outfit summary. Check the normal body `C0600_001`, weapon `W1101_002` at `LOC_WR01` and accessory `A0002_003` at `LOC_A01`. The tooltip also gives the `DbAttach` attachment IDs.

Search accepts part of a name, an alternate name from the card or the exact number with or without a hash. **Copy ID** and `Ctrl+C` in the list copy the selected item ID. The button at the top of the window copies the displayed body model ID.

## Switch to HDD

Choose HDD in the form list. Uni’s body changes to `C0610_001` and the weapon to `W1201_001`. This rifle has separate models for normal and HDD forms. With the standard parts selected, Uni has nine HDD modules.

Under Costume, compare **Standard HDD parts** and **Base HDD model**. The first assembles the modules. The second shows the body without them. The chosen costume returns when you switch back to normal. If the preview had to transfer a mount, the panel shows its original socket and the bone used to attach the item.

To check whether the weapon clips through the model, play an [animation](hero-motion.md), pause at a useful pose and compare it with **No weapon**. For the accessory, compare **No accessory**, **From costume** or **HDD default**. The last option leaves the normal costume’s accessory off the HDD form.

## Check Uni’s hair and accessory

Rotate the model to the side and switch between **From costume** and the blue serval ears. The accessory changes, while both ponytails and the fringe keep their colour. For a second check, try costume #300602. The header should change to `C0650_001`. Switch to HDD and check for `C0610_001`. The **Character form** selector still names the base form when you change only the outfit.

If you see gaps in the fringe with the default outfit, use a build containing the [hair preview fix](https://github.com/Frenodin/planeptune-studio/commit/04dba3a) and reopen the model. Studio refreshes the old preview automatically. The original texture uses its alpha channel as a mask. Keep that channel intact when editing the source.

## If an item is missing

The fitting panel opens from a built-in hero’s 3D viewer. It lists weapons, costumes and accessories with resolved models that belong to this character or are available to everyone. Stat-only armor and incompatible items belonging to other heroes are excluded. Clear the search and check the tab, owner and model on the [item card](hero-items.md).

Click **Default outfit** to restore the starting equipment and standard HDD parts. For a permanent change, use [item copies](hero-gear.md), [HDD looks](hero-looks.md) or [battle forms](hero-transformation.md). The fitting panel has no command to write the selected outfit to inventory.
