# Keyboard shortcuts

These are the application's defaults. Use **Ctrl+K** to search the Wiki itself. If a keystroke behaves differently than expected, check which control has focus first.

## Ten configurable commands

Open **Settings → Shortcuts**. Hover over a field to see its default binding.

| Shortcut | Command | Try it here |
|---|---|---|
| Ctrl+F | Catalog and mods search | Enter `200602` in the [catalog](catalog.md) or a package name in the library. |
| Ctrl+Shift+F | Search games | Open [global search](global-search.md) across available sources. |
| Ctrl+O | Open project | Select an [encounter project](project-start.md) (`.svsproject.json`). |
| Ctrl+S | Save | Save the active document in a supported window, for example while editing dialogue. |
| Ctrl+T | Keep record open | Pin a weapon before selecting another result. |
| Ctrl+W | Close tab | Close the current record tab. |
| Ctrl+Tab | Next tab | Switch between open records. |
| Ctrl+Shift+B | Compare | Open the [comparison view](compare.md). |
| Ctrl+Shift+R | Resources | Go to the [asset browser](assets.md). |
| Ctrl+Shift+L | Collections | Open [saved collections](collections.md). |

## Remap a command

Click the **Collections** field, press **Ctrl+Shift+J** and click **Apply**. Return to the catalog and open collections with the new shortcut. To restore only this command, press **Ctrl+Shift+L** in its field. **Reset** on this tab restores all ten bindings.

- Use **F2–F12** without modifiers, **Ctrl+Tab**, or **Ctrl** or **Ctrl+Shift** with a Latin letter.
- **Ctrl+A/C/D/V/X/Y/Z** are reserved. Alt combinations and arbitrary number keys are unsupported.
- Studio points to a duplicate field if two commands share a shortcut. Free one of the bindings first when swapping two commands. Resolve all duplicates before saving.

## Window-specific commands

| Context | Shortcuts |
|---|---|
| Main editor | **Alt+←** goes back. **F1** opens [help and lessons](lessons.md). |
| Settings search | **Ctrl+F**, then **Enter** for the first match or **↓** to focus the list. |
| [Scripts](script-editor.md) | **Ctrl+N/O/S** creates, opens or saves a script. **Ctrl+Space** lists suggestions, **Tab** or **Enter** accepts one and **Esc** dismisses the list. |
| [Lua debugger](script-debug.md) | **F9** toggles a breakpoint, **F5** runs or continues, **F10** steps while paused and **Shift+F5** stops while paused. |
| [Map camera](world-camera.md) | **F** focuses, **Tab** switches modes. Fly with **WASD** and **Q/E**, hold **Ctrl** for precision or **Shift** for speed. |
| [Game monitor](monitor.md) | **Ctrl+F10** shows or hides the in-game overlay. |

Follow each specialized window's own hints. In particular, debugger shortcuts inside the code editor are independent of the general command list.
