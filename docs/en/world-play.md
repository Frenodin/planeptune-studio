# Play Mode, patrols and SvS travel

Test the [switch and chest](world-actors.md) from the player's position, add a moving character and connect the section to an original SvS entrance. All three checks run inside Studio.

## Walk through both rooms

1. On section `001` of practice map `913207`, choose **Map objects**. Enter the clear starting position `−9 · 0 · 0` in XYZ or right-click the floor. Leave **Update** alone to avoid moving the selected object.
2. Click **Play Mode**. If the start is blocked, check headroom, ground support and active obstacles. If you changed the NavMesh, check actor radius and height.
3. Use **WASD** or the arrow keys. Direction depends on camera angle. Left-drag to turn the camera. Movement speed is 3 m/s or 6 m/s with **Shift**. Follow the XYZ readout. Pass through the area at `−7 · 0 · 0` and check for the message.
4. Move within 2 m of the switch. The panel shows the nearest object. Press **E** or click **Interact**. Check that the obstacle disappears and the chest becomes available.
5. Walk to `6 · 0 · 0` and press **E** by the chest. Check for `#100001 × 2` in the inventory. The log shows the last 16 messages. **Restart** resets the test inventory, events and positions.
6. Click **Back to editing**. The button also lists Esc. The simulation runs on a separate layout copy. Exiting restores the previous view and editable objects.

Play Mode checks which actions are available and warns about unsupported operations. Activating an enemy is reported as a battle request. The battle engine does not run here. For a scene link, check both the log and the [scene preview](story-player.md) that opens. Test inventory changes stay in the simulation.

## Add a patrol for Nepgear

Select **NPC**, find hero `#5` and enter `−6 · 0 · −4`. Keep scale at `1` and clear **Blocks movement**. Under **In-game movement** select **Patrol**, goal `−3 · 0 · −4` and speed `1.5` m/s. Click **Add**. Use **Update** for an existing entry.

| Behaviour | What to set |
| --- | --- |
| Stationary | Starting position. A stationary object can block the path. |
| Patrol | Second point and speed. The actor moves to the goal and back. |
| Track player | Speed and sight range. The actor returns to the starting position after losing the player. |
| Patrol and chase | Patrol goal, speed and sight. Pursuit takes priority while the player is nearby. |

Moving NPCs and enemies accept speeds of 0.1–12 m/s and sight ranges of 1–100 m. Keep patrol endpoints at least 0.6 m apart for export. Place both on the floor. Validation allows a vertical difference of less than 2 m from a suitable surface. A section supports up to 512 actors.

Start **Play Mode** again from the original player position. Under **NPC simulation**, choose Nepgear and enable **Follow selected NPC**. The panel shows frame, time, state, position, goal and remaining waypoint count. **Pause** freezes movement. **Step · 1/30 s** advances one frame. **Resume** returns to normal speed.

If the actor stands still, check the model assignment, event availability and [walkability](world-navigation.md). A waiting state can indicate nearby actors. A blocked start or goal calls for a mesh check. To try enemy movement, place **Enemy → Dogoo #110** separately. Keep it away from the spawn to prevent an immediate battle on entering the section in game.

## Link the section to the lakeside

1. In edit mode, create an **SvS portal** at `−9 · 0 · −4` with clear space in front of it. Select the new row and click **Link SvS**.
2. In **Two-way portal**, choose map `103001` and wait for the arrivals to load. Select arrival `#2` and click **Link SvS arrival**. This is an `IN` locator with a number local to the map.
3. Click **Travel**. The original map opens with the entrance in focus. This entrance has its own [exit to map 103002](world-triggers.md). The link to your section uses a separate action.
4. To check the reverse direction, open the same locator on the original map. Click **Open linked imported map…** and select the `….001.svsobjects.json` layout file beside your `.svsworld`. Studio checks the map, point number and position. Update the link if the point changes.
5. In **Play Mode**, approach the portal and press **E**. Give the original map view time to load. Close it and check the log for **Visited and returned**.

A section supports up to 128 linked portals. Keep just one portal per map and arrival pair across the entire [section set](world-export.md). In game, use **F6** at the marker to travel.
