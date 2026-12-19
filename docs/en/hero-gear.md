# Custom weapons, costumes and accessories

Build Polaris, a version of Uni’s Smart Rifle with TEC +5. Keep the original rifle and its availability intact. The new item will have its own ID and prices. The same steps work for a costume, accessory or piece of armor.

## Create Polaris

1. Open Smart Rifle #200602 in the catalog. Its modifiers are STR +13, INT +15 and TEC +3. You can [try the rifle on Uni](hero-fitting.md) and check both forms.
2. Click **Record editor**. Choose **Items** → **Weapons** and check that the right pane shows #200602. Click **Create copy**.
3. Keep the suggested free ID or enter `603106` if available. When the registry is present, check the result of **Suggest**. **Reserve ID** lets you claim a number early. Cancelling edits keeps the reservation. Use **Release** for an unused number you own.
4. Name it “Polaris”, enter “Uni’s rifle with a fine-tuned scope” as the description and set the buy and sell prices to `880` and `390`. Set TEC to `5`. The field stores the item’s final modifier. Entering `5` replaces the previous `3`.
5. Keep #200602 under **Model and bindings**. Click **Save**. Find #603106 with **Modified** enabled and check TEC and both prices. Clear the filter and verify that the original #200602 still has 750, 375 and TEC +3.
6. Add a [shop listing](hero-shops.md) and choose **Export tables** once both rows are saved. Creating a row alone does not grant the item to the player.

## Understand the appearance link

**Model and bindings** copies the selected item’s `custom_` data and icon. The list offers built-in items of the same category. Weapons and costumes are also filtered by owner. Set modifiers and prices separately. Changed names and descriptions are written as the same text to the local and English fields.

For example, Rifle #200601 uses normal model `W1101_001`, while #200602 uses `W1101_002`. Both use `W1201_001` in HDD. This explains why the two rifles look identical in HDD. To edit the surface itself, open [materials and textures](hero-materials.md). Several items can share a surface.

## Three more variants for Uni

| Source | Example free ID | Suggested change |
| --- | --- | --- |
| Mystic Black costume #300601 | 603107 | Add VIT `3`. The appearance uses body `C0600_001` and accessory `A0601_001` |
| Serval Ears - Blue accessory #400018 | 603108 | Add MEN `2`. Keep the original universal binding |
| Universal Bangle armor #500006 | 603109 | Change VIT from 2 to 4 and keep MEN 4. This record has no separate model to try on |

For each variant, choose the source, make a copy and give it a distinct name. Item IDs run from 600001 through 699999. The numbers above are examples. Other projects may already use them on your installation.

## Parameters and rollback

HP, AP_BASE, AP_MAX, STR, VIT, INT, MEN, AGI, TEC, SPD and LUK accept whole numbers from −99,999 to 99,999. **Attribute 1** is neutral, followed by fire, water, wind, earth, light and dark. Attributes accept −9,999 to 9,999. These limits validate the input. Check game balance separately.

To remove a saved copy, first reset any shop listings and rewards that refer to it. Then select the copy, click **Reset record** and confirm. To undo an applied export, restore the previous build. To continue without the item, use a save from before you acquired it.
