# One battle rule, three workflows

[Русский](Routes.ru.md) · [Python SDK](README.md) · [Lua](../../lua/SDK/Tutorial.en.md) · [Extensions](../../SDK/Extensions/README.md)

Use one level 1 Slaynu #110. When a hit brings HP to 50% or less, recover a quarter of maximum HP once. Test the arithmetic without launching the game.

| Goal | Tool | Where the result runs |
|---|---|---|
| Change one encounter member | Battle logic graph | Encounter mod |
| Generate reusable graphs | Python SDK | Python writes data outside the game. The encounter mod runs imported rules |
| Add custom conditions | Create Lua script | Handlers in a separate Lua mod |
| Find Slaynu in the catalog | Catalog extensions | Editor only |

## Build the node

1. Use a copy of your project. Select one enemy in **Encounter**. Open **Custom mechanics → Logic graph** and start with an empty graph.
2. Choose **+ Rule**. Keep **Battle start** as input. Choose **HP loss** and **Recover %**. Set **HP ≤ %** to 50, **Amount %** to 25, **Delay (s)** to 1 and **Uses** to 1. The delay limits repeats. The first qualifying hit takes effect immediately.
3. Choose **Simulate**. At one second the simulator takes away half of 100 HP. Expect 50 → 75. At 288 maximum HP the same rule gives 144 → 216. It cannot revive a defeated enemy.
4. Choose **Save file…** to keep a copy. To include this rule in the encounter mod, choose **Apply**, save the project and export the encounter. For the Lua comparison, use a copy without an applied node.

## Generate the same graph with Python

Copy SDK/Scenarios to a working folder. Run `python quick_heal.py` there with Python 3.9 or later. The [generator](quick_heal.py) writes `quick_heal.svslogic.json` next to itself. Rename any existing output before running again.

```python
from planeptune import Scenario

graph = Scenario()
graph.when("loss", "heal", 25, hp=50, seconds=1, limit=1)
graph.save("my-heal.svslogic.json")
```

Choose **Import…** in an empty graph, open the JSON and simulate again. Import replaces the current graph. Save to a new file and compare using `Scenario.load(path).rows`. The file contains the rules. Selecting a member supplies the target ID. See [second_wind.py](second_wind.py) for branching.

## Convert to Lua

Open the graph for the desired enemy and choose **Create Lua script**. Check `local target` against the member ID. A clone can have an ID other than 110. Use a single target with that ID for this exercise. Multiple instances sharing one ID need separate selection by handle.

Run `battle.start`, then `battle.hit` or `timer`. F5 alone does not lower HP, so there is no healing at full health. Use the graph simulator to test an HP change. In game Lua samples on events while the encounter graph samples more often. Brief changes between samples may yield different results.

For the Lua version export the script, [enable it with its dependencies](../../lua/SDK/Tutorial.en.md) and leave the original rule out of the encounter. If previously applied, remove the node in a copy of the encounter, apply and rebuild it. To switch back to the graph, disable the script package in the profile. Running both versions can apply healing twice.

## Add a catalog filter

Open **Catalog extensions** and copy the path shown there. Place [slaynu.svsext.json](../../SDK/Extensions/slaynu.svsext.json) in that folder and reopen the window. This API 1 filter selects enemy records with ID 110 and level at most 1. Select **Test Slaynu** and open the record. To reset, move the added JSON out and reopen the window. This filter leaves the encounter and profile unchanged.
