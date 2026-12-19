# Hero and enemy cards

Start with a character card to find Uni’s rifle or trace a drop of Healing Grass back to a Dogoo. The card connects a game table row to gear, skills, drops and 3D assets. The examples use PC build 11797782.

## Follow Uni’s equipment links

1. Select **Heroes** in the catalog and look up Uni by name or ID `6`. Open her card.
2. Check the starting level of 1, 307 HP and 8–14 AP. These values come from `DbCharaPlayer`. Your save also reflects levels gained and equipment worn.
3. Under **Equipment**, open Rifle #200601. Check the [item card](hero-items.md) for STR +9 and INT +10. Return to Uni and follow the same links for costume #300601 or armor #500006.
4. Find #6002 in her learned skills list. The card gives level 9 as the requirement. Open the [skill card](hero-skills.md) to examine the action and unlock rule.
5. Choose [View in 3D](hero-viewer.md) to inspect a model, animation or weapon placement. Choose [New hero](hero-wizard.md) to use this fighting style for a separate character.

## Read the values

| Fields | What the card shows |
| --- | --- |
| HP and AP | Health, followed by base and maximum action points |
| STR, VIT, INT, MEN | Strength, vitality, intelligence and mentality |
| AGI, TEC, SPD, LUK | Agility, technique, speed and luck |
| Game ID and model | Uni’s hero ID is 6. Her normal model number is 600 and the key is `C0600_001`. The last three digits identify the colour variant |
| Motion | The name of the motion parameter set, `Uni` in this case |
| `datas_[…]` and `PathID` | The row position in an array and the Unity object number inside a resource file. Use the game ID for hero lookup and skill assignment |

**Game record and assets** lists the table path and resolved model variants. The command to show the file in Explorer selects the table container. For the model file, check the line with the key `C0600_001`. The 3D button is available when the editor resolves the main prefab, a ready-made Unity object.

## Why the Dogoo has two entries for the same drop

1. Open enemy #110. Look for a level 1 Dogoo with 288 HP and model `C5001_001`.
2. Under **Enemy drops**, find two entries for Healing Grass #100001. Each occupies its own slot in the random drop array, with table values of 85 and 70. Adding these numbers will not tell you the chance of receiving the item.
3. Follow the link to the grass. In its uses list, find enemy #110 and check the slot numbers. The same links help trace shop listings and treasure contents.
4. For encounters that use copies of this record, open the relevant project and check **Where used**. An empty list applies to the current project.

To change how this Dogoo behaves, open [Enemy AI](hero-ai.md). Reading cards, following links and checking stats leave the game and your save untouched.
