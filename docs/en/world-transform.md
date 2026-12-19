# Move, rotate and group objects

Two breakable objects stand close together by the lake. Group them, move them half a metre and compare rotating the pair with turning each object in place.

## Edit one object

Open the [detailed scene](world-map.md) for map `103001`. Search for `MapLocator_DESTROY_OBJECT_1` and choose the exact match near `−41.60 · 6.02 · −59.12`. The second locator, `MapLocator_DESTROY_OBJECT_2`, is near `−44.22 · 6 · −58.53`. Hide triggers to make both objects easier to pick.

Click **Edit**. Position, rotation and scale use different reference points.

| Field | What to enter |
| --- | --- |
| X, Y, Z | Final map coordinates from −100,000 to 100,000. Y is height. A mesh may show the model centre. |
| Yaw, ° | A turn relative to the original orientation, from −360 to 360°. |
| Scale, × | An overall multiplier from 0.01 to 100. A value of 1 keeps the original size. |
| Tilt and axis multipliers | X and Z tilt use the yaw limits. Scale on each axis equals overall scale times its axis multiplier. Both factors and the product must be within 0.01–100. |

For example, leave overall scale at `1`, set the Y multiplier to `0.9` and click **Save**. The object becomes 10% shorter. A decimal point or comma works. Check the base and the [interaction volume](world-triggers.md). When the form says **Model centre · all LODs**, the change covers every level of detail for that model.

**Cancel** closes the current input. **Restore original** clears the complete saved transform, including earlier offsets. To discard just your last edit before working on the pair, press **Ctrl+Z** in the viewport.

## Drag and snap

Choose a tool on the toolbar. In camera mode W and E move the camera. Once a transform tool is active they switch to **Move** and **Rotate**. R activates **Scale** even from camera mode if the selection supports it.

| Action | How to do it |
| --- | --- |
| Move | Drag an arrow along one axis or drag the centre across the XZ plane. |
| Rotate | Drag the ring around the desired axis. |
| Resize | Drag an axis to stretch or the centre to scale uniformly. |
| Place the base | **Drop** or **End** looks for a visible surface underneath. **Follow surface** repeats this while moving along X and Z. |
| Cancel a drag | Press Esc or right-click before releasing the left button. Releasing it saves a valid edit immediately. |
| Undo and redo | Press **Ctrl+Z** or **Ctrl+Y**, or use the toolbar. Map history keeps up to 64 steps in the current scene session. |

Expand **Snapping**. Turn on **Grid** and choose steps for position, angle and scale. The initial steps are 0.25 m, 15° and 0.1. **Align to grid** immediately rounds the position, including Y. Check the height again.

With **Vertices** enabled, drag the centre to a vertex on visible environment geometry. Drag an arrow to constrain the adjustment to one axis. Hold Alt to bypass snapping and surface following temporarily. If there is no support underneath, show the environment layer and exit isolated inspection.

## Save the pair as a group

1. Select the first locator, activate **Move** and Ctrl-click the second model in 3D. Check that the selection shows two objects. Ctrl-click an additional member again to remove it. Switching to camera mode clears the extra selections.
2. Expand **Object groups**. Enter `Lakeside crates` and click **+ Selection**. Names can be up to 80 characters. An existing name adds your selection to that group.
3. Click **Select**. Enter offset `0.5 · 0 · 0`, yaw `15` and scale `1`. Enable **Shared pivot** and click **Transform group**. The positions rotate about the mean centre of the pair and shift 0.5 m along X.
4. Press **Ctrl+Z**. Select the group, re-enter the values and clear **Shared pivot**. Each crate now turns around its own centre. Group fields apply to the current state and reset after use.
5. To remove a member, pick it, choose the group and click **Exclude**. **Rename** changes the group name. **Ungroup** dissolves the group and leaves the objects in place.

Keep a spawn point and its individual members out of the same group. Choose available models and locators. Script rows, nodes without a model and members of an open encounter project cannot join.

## Link groups on several maps

To update several existing groups together, open **Mod project → Map groups**. A template shares offset, yaw and scale. Each group keeps its own members.

1. Click **Load groups** in the current project. Under **Map and group**, pick an unlinked group. Enter a unique template name of up to 80 characters. Click **New template…**, review the plan and click **Apply**.
2. Pick another unlinked group and the desired **Shared template**. Click **Link…** and **Apply**. An object cannot belong to two linked groups.
3. To shift both groups, enter X `0.25`, leave other offsets and yaw at zero, and set scale to `1`. Click **Preview changes**. The plan covers all linked groups. Values are relative to the pose at the time of linking. Changing X to `0.5` sets a total offset of half a metre from that pose.
4. Check **Keep local edits** in the plan. If you adjusted one object's X coordinate separately in 3D, the template preserves that field. Other fields can still update. Apply the plan and reopen affected maps.

Preview again after changing a field. If membership changes or template versions conflict, use **Unlink… → Apply**. Current positions are preserved. For an older group missing its original pivot, use **Select → + Selection** in 3D and refresh the project. You can undo a template operation in project history. A [single-map export](world-map.md) uses the resulting transforms.
