# C# APIs for quests, conversations and ADV

A journal request, a field choice window and an insertion into an existing scene use three different adapters. Here are independent examples about a night shift. Save the desired JSON in `Resources` and reference the [corresponding DLL](script-adapters.md). Register it in the `Start` method of a [game plugin](script-plugin.md).

## A collection request

The call `Svs.Quests.QuestApi.RegisterCollection(context, "supply", "supply.json")` returns a string key. The adapter creates a `DbTweetOrder` with an `ITEM_COLLECTION` objective. For progress outside the native journal use [Lua quests](script-quests.md).

```json
{
  "id": 8210005,
  "account": 1046,
  "nameId": 9210008,
  "commentId": 9210009,
  "name": "Restock the post",
  "comment": "Bring two energy lumps for the night shift.",
  "requireQuest": 2170,
  "map": 108001,
  "objective": {"item": 100016, "count": 2},
  "reward": {"item": 100014, "count": 1}
}
```

The example requires completed quest `2170`. At the Entrance Floor `108001` the player needs two **Energy Lumps** `100016`. The reward is one **Life Fragment** `100014`. Account `1046` was checked in `DbTweetAccount`. In the base data `8210005` is free in `DbTweetOrder` and `9210008` and `9210009` are free in `StrTweet`. Compare these numbers with other mods.

Both strings must be nonempty. The name and comment receive different text IDs. Counts in `objective` and `reward` are integers from 1 to 2,147,483,647. The map, prerequisite quest, account and both items must exist. One collection goal and one reward are supported.

- `QuestApi.AcceptInField(string key)` returns `bool`. It requires the specified map, a ready UI, no outstanding game event, a completed prerequisite and permission from the game to accept.
- `QuestApi.ReportInField(string key)` returns `bool` for an accepted, unfinished request when the game allows reporting.
- During table loading look for `quest.bound`, `quest.available` and `quest.rejected`. Registration does not accept a request automatically.

## A conversation that remembers two answers

The call `Svs.Dialogues.DialogueApi.Register(context, "shelf", "shelf.json")` returns a key. Call `DialogueApi.Open(key)` later to receive a `bool` indicating whether the window opened. This requires the right map, completed `requireQuest` and a ready field without an active menu, dialogue or pause.

The example uses `memory = 248` to illustrate the format. Find a free cell in your project before using it. The choice writes to game global memory. The example index is not reserved.

```json
{
  "title": "Night shift",
  "map": 108001,
  "requireQuest": 2170,
  "memory": 248,
  "intro": {"speaker": "Porter", "text": "The last crate is here."},
  "question": {"speaker": "Porter", "text": "Which shelf?"},
  "branches": [
    {
      "value": 41,
      "answer": "Left",
      "reply": {"speaker": "Courier", "text": "Near the door."},
      "outcome": {"speaker": "Porter", "text": "Left shelf marked."},
      "recall": {"speaker": "Porter", "text": "Your crate is on the left."}
    },
    {
      "value": 42,
      "answer": "Right",
      "reply": {"speaker": "Courier", "text": "By the window."},
      "outcome": {"speaker": "Porter", "text": "Right shelf marked."},
      "recall": {"speaker": "Porter", "text": "Your crate is on the right."}
    }
  ]
}
```

1. First opening shows `intro`. Press `Enter` to reach the question. Keys `1` and `2` select an answer. The choice writes `41` or `42` immediately.
2. The `reply` leads to `outcome`. Press `Enter` to advance. `Esc` closes the window. Closing after the choice preserves the answer.
3. On the next opening the chosen branch provides `recall`. An unknown nonzero value in the cell prevents opening. Two active dialogue definitions cannot share one cell.

The `memory` range is 0–255. Supply exactly two branches with different positive values and different nonempty answers. Each line must contain `speaker` and `text`. The adapter pauses game time during the conversation. The `DialogueApi.IsOpen` property reports whether the window is open. The `DialogueApi.AllowFieldInput()` method returns false during the conversation and on the frame it closes.

## Insert a line before an ADV row

The call `Svs.Scenarios.ScenarioApi.RegisterDialogue(context, "night", "night.json")` registers a resource without a return value. It requires a loaded PC slot with a `.sav` file. The example demonstrates an insertion anchored to the inspected version of `scenario_00020170.csv` in `Game/Event/Scenario`.

```json
{
  "format": 1,
  "scenario": 20170,
  "assetSha256": "24c071ec667b349d96440ea8d7bae7eae7c0a95016b18291c4945f36d1903af4",
  "beforeRow": 13,
  "anchorVoice": "000020170130001",
  "speaker": "Dispatcher",
  "message": "The night shift has checked in."
}
```

Check `assetSha256` against the original `TextAsset` bytes in your version, including BOM and line endings. The `beforeRow` value is a one-based row number before any insertions. The selected `eTALK_SET_ALL` row must match `anchorVoice` exactly in its fourth field. Leading zeroes matter. A second resource with the same scenario and row is rejected.

The adapter inserts a silent line using the original actor layout. In `DialogueEvent.Expand` the text goes into cell index `8`. This example targets the comma-delimited layout. The English version of this scene has a different hash and the editor reads its message from cell `10`. Changing the hash cannot resolve the layout difference. Check support for the specific source file.

Format `1` takes a single `message` and records completion. Format `2` replaces it with `if` containing `completed` such as `studio.routewatch:night`, plus `then` and `else` objects. Each branch has its own `message` and a `bool` field `recordCompletion` to mark completion. State `done` selects `then`, otherwise `else` runs. Keep commas, semicolons, double quotes, line breaks and NUL out of text cells.

Event state lives beside the save in `.svs-events/<slot name without extension>/`. For an anchor mismatch check `scenario.asset-skipped` and `scenario.error`. See the format implementations in [QuestApi.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Quests/1.0.0/Adapter/QuestApi.cs), [DialogueDefinition.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Dialogues/1.0.0/Adapter/DialogueDefinition.cs) and [DialogueEvent.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Scenario/1.2.0/Adapter/DialogueEvent.cs).
