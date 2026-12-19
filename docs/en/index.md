# Planeptune Studio

Planeptune Studio is a Windows editor and mod manager for **Neptunia: Sisters VS Sisters**. This guide follows **0.1 Beta.1** with tasks you can repeat on your own files. Start with [installation](install.md) or pick a task below. Download the [practice files for eight exercises](exercises.md) to follow along.

## Your first ten minutes

1. **Explore the catalog.** In the [game editor](catalog.md), look up Uni with `#6`. Follow her equipment links, then find Smart Rifle `#200602`. The [asset browser](assets.md) explains why one weapon has three results.
2. **Try a loadout.** In the [3D viewer](hero-fitting.md), select the rifle and the blue serval ears. Rotate the model and compare how the weapon attaches across forms.
3. **Build a file.** Complete [First mod](first-mod.md), add the result to a [clean profile](profiles.md) and review which files it would install.

You can leave the game closed for all three exercises. The battle, in-game scripting and map testing guides explain when you need a test client.

## What would you like to change?

| Task | Start here | Check the result |
| --- | --- | --- |
| Recreate the scene above | [Dogoo by the lake](world-map.md#s6) | Turn one instance of #110 by 35° and scale it to 82% |
| Change a chest’s contents | [Map loot](world-loot.md) | Check the locator, item, quantity and currency |
| Place a group of opponents | [Build an encounter](world-encounter.md) | Inspect the radius, roster and ground height |
| Prepare a new hero | [Character wizard](hero-wizard.md) | Check the ID, base hero, forms and growth |
| Give Ram Venom Shot | [Skills](hero-skills.md) | Ram learns it at level 18 and Uni keeps her original unlock |
| Change a pause in a conversation | [Quests and scenes](story-quests.md) | Check the script row, duration and command order |
| React when an enemy appears | [Lua in the editor](script-start.md) | Look for `Scout #110 / 288 HP` in the log |
| Combine several mods | [Conflicts](conflicts.md) | Review the final value of each disputed field |

## Can I bring something over from another game?

Open the [support table](import-support.md). Each game has a platform, a set of required files and its own list of operations. With [Re;Birth2](import-rebirth2.md), for example, you can go from an archive to Uni’s model and select a motion. Some other sources support only a file listing.

Studio targets one game. After opening a model from another title, check its skeleton, form and transfer options for Sisters VS Sisters. [Trying on a loadout](import-sets.md) and [setting up a hero](import-heroes.md) cover different parts of that process.

## Using this wiki

- Press **Ctrl+K** or **/** to search articles. Try `6043`, `#6043` or `№ 6043` to find the same skill. Search for `enemy.spawn` to find an event. You can also paste an error message. Use the arrow keys to select a result and press **Enter**.
- **RU** opens the same article in Russian. The moon switches themes. On a narrow screen, open the menu at the top left.
- Click a screenshot to enlarge it. Select **Play GIF** to see a sequence. Stop it and follow the adjacent steps at your own pace.
- [All articles](contents.md) includes [file formats](layout.md), [Studio shortcuts](keys.md) and [known limitations](limits.md).

> Back up your project and game saves before applying your first profile. If the catalog fails to open, check the [game build and SVS Fix](errors.md) first.
