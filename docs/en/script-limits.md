# Lua limits and troubleshooting

First identify where processing stopped. A syntax check compiles the source, a local run invokes one handler and the game adapter checks live objects and whether actions are possible. A successful check alone cannot confirm execution of a command.

## Printing a table fails

Calling `print(e)` in a handler raises `expected a finite number, boolean or UTF-8 string up to 2048 bytes`. The event table cannot be logged directly. Print individual fields.

```lua
svs.on("enemy.spawn", function(e)
    local enemy = svs.enemy.get(e.handle)
    print("available", type(enemy))
    if type(enemy) == "table" then
        print("level", enemy.level, "hp", enemy.hp)
    end
end)
```

The default `F5` test for `enemy.spawn` prints `available table` and `level 1 hp 288`. Logging `nil` can reveal a missing field. Both `print` and `svs.log` use the same quota.

## Execution environment

Available names are `assert`, `error`, `ipairs`, `next`, `pairs`, `select`, `tonumber`, `tostring`, `type`, `math`, `table`, `string` without `dump`, `utf8`, `_VERSION`, `print` and `svs`. Libraries `os`, `io`, `debug` and `coroutine`, loaders `require` and `load` and function `pcall` are unavailable. Keep helper functions in the script file. Take time from [an event or snapshot](script-events.md).

| Limit | Value |
|---|---|
| Source | Up to 128 KiB of UTF-8 with no NUL. Lua text only |
| Lua memory | 8 MiB |
| Execution | Checks every 1,000 instructions. Stops at block 1,000 or over 150 ms at a check. Final limit 200 ms. Time waiting at a breakpoint is excluded |
| Log | 64 entries per call, up to 16 values and 2,048 UTF-8 bytes per line |
| Scalars | Finite numbers, booleans or UTF-8 strings up to 2,048 bytes. Maximum absolute integer 9,007,199,254,740,991 |
| Commands | Up to 32 per call, including scene steps and reward |
| Game queue | Up to 256 waiting calls and up to 8 message hops |

The two seconds in `Lua timeout (2 s)` refer to waiting for the worker process. Scripts have much less time. Use the [profiler](script-profile.md) for measurements.

## Common messages

| Message or symptom | What to check |
|---|---|
| `unknown event` | Check case and punctuation against the [event list](script-events.md) |
| `duplicate event handler` | Put both branches in one handler or call two local functions |
| `no handlers` | A project needs at least one `svs.on` registration. Use the [console](script-console.md) for a single statement |
| `handled = false` | The selected event has no handler. A log from top-level code does not establish that the function ran |
| `invalid arguments` | Check [types and order](script-api.md). Pass integer `2` instead of float `2.0` for `i` and `k`. Use `math.floor` for computed values |
| `invalid state key` | Restrict the [key](script-state.md) to ASCII. Put localized text in the value |
| `script instruction or time limit` | Remove wait loops. Save progress and resume on a later event |
| `read-only console` | Stand queries are read-only. Move writes to a handler and test it locally |
| `lua.stale` | The context changed during execution. Check map and save transitions |
| `lua.limit` | Check event frequency and message loops between mods |

## When the game result differs after a successful Lua run

Find `lua.log`, `lua.action`, `lua.done` and `lua.error` by mod ID and event. The worker first builds and validates the queue. Then the adapter applies commands in order. A failure late in the queue can leave earlier effects in the game. State and quest book updates for that invocation are then discarded.

Reduce the handler to one read and one command. Compare current ID, instance handle, field availability and battle phase. Check which actions already ran before retrying. See the exact checks in [main.rs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/src/main.rs) and [Session.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/Bridge/Session.cs).
