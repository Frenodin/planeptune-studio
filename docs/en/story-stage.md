# Frame a shot and check the cast

In [scene playback](story-player.md), separate commands control the backdrop, models, text and effects. If you see the line but no character, find the command that creates the model and check its trace. You can move the camera to inspect the composition without changing the project.

## Inspect a shot

1. In quest `1020`, scene `10020`, click **▶ Play saved**. Enable **3D** if available. Advance to the second line.
2. Use the wheel over the upper 70% of the preview to zoom. Right-drag to pan. Scrolling near the bottom of the window leaves the zoom unchanged.
3. Clear **3D** to check text against the backdrop alone. Switch it back on. Model animation updates at up to 20 frames per second.
4. Click **Camera** to restore the initial 3D view with a 48° field of view. The wheel adjusts it between 14° and 75°. Resetting the camera leaves playback and the backdrop's own offset in place.

Mouse adjustments last only for this preview. To save a move, edit [commands in an existing scene](story-commands.md) or add a shot to [your storyboard](story-board.md).

## Identify the right model

In the original script of `10020`, row 9 creates Histoire's model `1500`. On row 18, `eCHARA_CREATE` creates Nepgear under key `500`. The next rows set her offset, order and initial position. Nepgear speaks on row 22, or 24 after you add the pause.

Key `500` identifies the model. For commands that take her hero ID, such as a voice override, Nepgear is `5`. Check which ID the first argument expects. The player searches the catalogue for hero models and their prefab variants. It can display up to six models at once. Creating a model under a key already in use replaces the previous model.

| Command | What to look for |
| --- | --- |
| `eCHARA_SET_IN_POS` | Positions the model immediately. The viewer multiplies X by 1.9 and takes Y and Z from the command. |
| `eCHARA_SET_POS` | Moves to the specified point and turns automatically. X, Y, Z and duration follow the key. Playback waits up to 10 seconds. |
| `eCHARA_ADD_POS` | Moves relative to the current X and Y. Two consecutive steps add up. |
| `eCHARA_SET_SCALE`, `eCHARA_SET_ALPHA` | Scale on two axes and opacity. Model depth follows the absolute X scale. Opacity stays within 0–1. |
| `eCHARA_SET_ORDER`, `eCHARA_SET_OFFSET` | Order makes a small adjustment to depth. Nonzero additional offsets are unsupported. |
| `eCHARA_SET_POSE` | Value `2` after the key selects battle idle. Other values select dungeon idle. If the clip is missing, the player looks for an available `_Idle` clip. |
| `eCHARA_DELETE` | Removes a model by key. Value `-1` clears the entire cast. |

If the trace says “No model”, find the preceding `eCHARA_CREATE` with the same key. Check your route through the choices, model deletion and any loading message. Facial expressions with `eCHARA_SET_EXPR` and custom animations with `eCHARA_ANIMATION` have no dedicated playback. The former appears on original row 32 of scene `10020`.

## Follow the backdrop

In quest `1010`, scene `10010`, original row 6 offsets the backdrop to Y `-315`. Row 13 scales both axes to `1.5` over 1 second. Row 16 sets X `786`, Y `0` with a `0.75` second transition. Check the order of these three actions in the trace.

- `eBG_CREATE` and `eBG_CHANGE` read the picture number from the third argument. `eBG_DELETE` removes it.
- `eBG_SET_SCALE` scales the picture along X and Y. The X scale also determines the 3D camera zoom. `eBG_SET_POS` moves the picture and camera. Picture coordinates use a 1920 × 1080 reference frame.
- Playback spends up to 30 seconds on each backdrop movement. `eFADE_START` hides the backdrop and models, and `eFADE_END` brings them back. A fade takes up to 10 seconds. `eWAIT_TIME` pauses for up to 60 seconds.

## Create an effect and then play it

In quest `1200`, scene `10200`, row 33 uses `eEFFECT_CREATE` to create hidden group `1` of type `2` with resource `4`. Row 34 uses `eEFFECT_PLAY` to show group `1`. Row 41 uses `eEFFECT_DELETE` with key `-1` to clear all effects. If you create a group and go straight to dialogue, the effect stays hidden until you play it.

Move a group with `eEFFECT_SET_POS` and end it with `eEFFECT_END`. Playback supports up to eight groups of type `2`. On this build the reader extracts six particle layers from `EF_EV_004`. It samples up to 16 layers per resource to approximate particle size, colour and motion.

On original row 58 of scene `70`, `eSHAKE_ALL_Y` shakes the entire shot vertically. Other targets include the backdrop with `eSHAKE_BG` and an actor with `eSHAKE_CHARA`. There are axis-specific variants and a stop command, `eSHAKE_STOP`. Playback repeats the shake three times, caps amplitude at 80 and limits each half-cycle to 0.02–0.2 seconds. A short form with too few arguments is reported as unsupported.

Still illustrations with `eSTILL_*`, movie playback with `CINEMA_PLAY` and sound effects with `eSOUND_SE_*` may also go unrendered. Check [music and sounds](story-audio.md) and [movies](story-movies.md) in the media browser. Keep commands the game needs even when playback shows only part of the shot.
