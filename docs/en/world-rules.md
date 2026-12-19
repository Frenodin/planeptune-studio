# Build and test a battle logic graph

After a heavy hit, Sentry will return to 75% HP once, lose 5% twice, then recover 15%. Build three rules and check them in the editor's ten-second simulation.

## From the form to a graph

Select Sentry in your [encounter project](world-encounter.md). Under **Combat profile → Custom mechanics**, there are two ways to edit the same rules. **+ Rule** adds a row directly to the form. **Logic graph…** opens a window with nodes and links. Fix highlighted values in the list before opening it.

Click **+ Rule** in an empty graph. On the first node, choose **Battle start**, **HP loss** and **Set HP to %**, then fill the numbers from the table.

| No. | Input | Signal | Action | HP ≤ % | Amount % | Delay (s) | Uses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Battle start | HP loss | Set HP to % | 60 | 75 | 1 | 1 |
| 2 | After #1 | Timer | Drain % | 100 | 5 | 2 | 2 |
| 3 | After #2 | Timer | Recover % | 70 | 15 | 3 | 1 |

1. Click **Out ●** on the first node, then **+ Rule**. The new node gets **After #1** as its input. Fill in row 2.
2. Add the third node without choosing an output first. Now click **Out ●** on node 2 and the left input button on node 3. Its input should read **After #2**. Fill in row 3.
3. Drag the cards by their title bars. **Arrange** lays them out by dependency depth. Check numbers and inputs. Dragging changes the layout in the window. Rule numbers determine processing order.
4. Click **Simulate**. If Studio points to a node number, fix the values and try again.

## Read the simulation trace

Regardless of the enemy's stats, the simulator starts at 100 HP and sets HP to 50 at the first second. It samples once a second from zero through ten, showing the first 15 triggers and the final result.

| Time | Node | HP | Reason |
| --- | --- | --- | --- |
| 1 s | 1 | 50 → 75 | A loss took HP to 60% or less. Node 2 starts timing immediately. |
| 3 s | 2 | 75 → 70 | Two seconds have elapsed. Node 3 starts timing. |
| 5 s | 2 | 70 → 65 | Second and final drain. |
| 6 s | 3 | 65 → 80 | Three seconds have passed since node 2 first ran. HP is within the 70% threshold. |

At ten seconds you should have **80 HP**. Change the final threshold to 60. Node 3 will stay idle and the result will be 65 HP. Restore 70 and simulate again. Click **Apply** to transfer the rules to the form, then **Save project**. **Cancel** closes the graph without applying its edits to the form.

## How rules run

- Each clone supports up to 12 rules. A node takes either battle start or one earlier rule as its input. It unlocks after its parent runs **once**. An output can feed several later nodes. Backward links and cycles are blocked.
- **Timer** waits before the first use. **HP loss** and **HP gain** can first trigger as soon as the corresponding change occurs. A delay of 1–600 whole seconds sets the minimum interval between uses. After the delay, loss and gain signals still need a matching change. Choose 1–99 uses.
- **HP ≤ %** checks current health. **Amount %** uses maximum HP. Both fields accept 1–100. The amount rounds to the nearest whole unit with a minimum of 1. **Recover** adds it, **Drain** subtracts it and **Set** assigns it. A rule cannot reduce a living clone below 1 HP or revive a defeated one.
- Loss and gain are determined at the start of processing by comparison with the end of the previous sample. A change by node 1 immediately affects subsequent threshold checks. It does not create a fresh gain signal within that same sample. [Status and phase](world-balance.md) checks follow the rules.

To disconnect a node, click its input with no output selected. When you delete a graph node with **×**, its children inherit its previous input. Deleting a row in the main form sends its direct children back to **Battle start**. Check the chain after either operation.

## Move a graph to another project

In the graph window, click **Save file…** and save `lookout-cycle.svslogic.json`. On another member, choose **Logic graph… → Import…**. Save the current graph before confirming replacement. Click **Simulate → Apply** and save the project. The file stores rules without an enemy ID or card positions.

The `svslogic-v1` format accepts files up to 64 KiB. Only `format` and `rules` belong at the root. Each rule has exactly seven integer fields. `after` is 0 or an earlier node number. `signal` is 0 for timer, 1 for loss and 2 for gain. `action` is 0 for recover, 1 for drain and 2 for set. `hp`, `amount`, `seconds` and `limit` match the numeric fields in the table.

### Recreate the example in Python

Copy `SDK/Scenarios` to a working folder. Create `cycle.py` beside `planeptune.py` with the following code. Use Python 3.9 or newer. Choose a new output filename if you want to keep an older version.

```python
from planeptune import Scenario
s = Scenario()
start = s.when("loss", "set", 75, hp=60)
drain = s.when("timer", "drain", 5, after=start, seconds=2, limit=2)
s.when("timer", "heal", 15, after=drain, hp=70, seconds=3)

s.save("lookout-cycle.svslogic.json")
assert Scenario.load("lookout-cycle.svslogic.json").rows == s.rows
```

Run `python cycle.py` in that folder and import the result into Studio. The `when` method returns the number of the newly added rule. To apply the graph to an in-memory copy of a document, use `updated = s.attach(project, 7302)`, where `project` is the parsed project dictionary and `7302` is the actual clone ID. You may also pass `battle=...` to select a battle. Exactly one clone must match. The method returns a new dictionary. The [SDK module for this release](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/planeptune.py) contains the validation rules for every field.

### Send to Lua

[**Create Lua script**](script-graph.md#s3) sends the current graph and the clone's game ID to the script editor. This closes the graph and skips **Apply**. Save the graph file first. If you change the clone's ID, update the script target. If you choose to run the mechanic through Lua, remove its duplicate from the enemy form before building so two handlers do not change HP simultaneously.
