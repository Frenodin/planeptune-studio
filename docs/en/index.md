# Planeptune Studio

A Windows editor and mod manager for **Neptunia: Sisters VS Sisters**. New to **0.1 Beta.1**? Start with [installing Studio](install.md), pick a task below or download [files for nine exercises](exercises.md).

## What do you want to do?

- **Make your own mod.** In [the no-code lesson](make-mod.md), lower the price of a Beam Saber from 750 to 600. Check it in a separate profile, turn it off and restore it.
- **Use a file you downloaded.** [Identify the file](install-mod.md), import the packages into a profile and review the result. Deploying to a test client is a separate step.
- **Find out why nothing changed in game.** [Trace your edit](mod-help.md). Your project, profile and installed game can show different values.
- **Explore Studio first.** Find Uni by ID 6 and her Smart Rifle #200602 in the [catalog](catalog.md). [Try a loadout in 3D](hero-fitting.md) or [practice on a training copy](project-practice.md).
- **Write a script.** The First mod button in Studio opens the [Lua greeting](first-mod.md). You can skip this exercise when editing prices.

Keep the game closed for these first checks. [Download the practice files](exercises.md) if you want to try more examples.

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
