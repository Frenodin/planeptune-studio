# Skeleton, vertex bindings and the weight brush

If a cuff follows the palm, check which bones move the fabric. A joint offset changes the position of that joint and its descendants. A skin weight determines how much motion a vertex receives from one bone. For Vega’s cuff, start with a single vertex and compare the result as the wrist bends.

## Inspect the skeleton

1. Open **Models and forms** in the [hero wizard](hero-wizard.md). Assign [your own model](hero-blender.md) to a form and select it in the preview. The editor is disabled for **From prototype**.
2. Click **Skeleton and weights…**. Search by bone name or ID, or left-click a joint. The selected joint turns gold. Check its parent and the number of vertices it influences.
3. Click **Focus**. Right-drag to rotate and scroll to zoom. **Fit skeleton** frames the full rig. Pink marks joints with an offset or weight transfer.

## Move a joint or transfer all its weights

On a copy of the project, select a cuff helper bone with a parent. Keep the weight transfer pointed at the bone itself. Enter local offsets of `0`, `3`, `0` mm, click **Apply** and check where its children moved. The axes depend on the parent. Use whole numbers from `-250` to `250` mm. A root joint cannot move. **Reset joint** clears the selected joint’s offset and transfer.

If **all** the helper’s weights should move to the forearm, choose the forearm under **Transfer skin weights to** and click **Apply**. Check the affected vertex count. Chains like `A → B → C` and cycles like `A → B → A` are invalid. For a common target C, assign A and B directly to C. If only a few vertices are off, keep the transfer unchanged and open the brush.

## Correct the cuff with the brush

1. Select the left forearm, for example `Character1_LeftForeArm`, and click **Weight brush…**. Blue means 0% influence from the selected bone and red means 100%. The brush shows the bind pose before joint transfers.
2. Choose **Set weight**. Set radius to `0` and weight to `75`%. Left-click the edge of the cuff. A zero radius changes the closest vertex of the triangle. Read its ID and final weight below. Record the ID, switch to the hand bone and check the remaining share.
3. For an exact edit, enter a zero-based ID and click **Change one vertex**. Each vertex receives up to four influences. The other bones share the remainder in proportion to their weights. If only one bone influences the vertex, add a second influence before reducing the first.
4. Return to the forearm. For adjacent points, try a radius of `8` mm with **Soft edge**. Paint a short stroke with the left button. The centre gets the target weight and the stroke weakens towards the edge. The radius reaches up to 200 mm in every direction. Rotate the model to check the inside and nearby parts.
5. Use **Undo stroke** (`Ctrl+Z`) and **Redo** (`Ctrl+Y`). The brush keeps up to 20 strokes. In **Restore original** mode it removes a vertex’s manual changes for all bones at once.

## Save the result to the project

Click **Apply** in the brush. Check the edited vertex count in the skeleton window and click **Use in wizard**. Closing either window with its close button cancels changes still held in that window. **Reset joint** leaves brush strokes intact.

In the wizard, inspect the silhouette and available [motion](hero-motion.md), save the project and reopen it. Select the same form and model. A rebuilt model can have different vertex numbers. Check positions again before transferring any edits manually.

If the brush reports `Brush mesh`, check mesh size and weights. The editor accepts up to 250,000 vertices and 1,000,000 triangles on this mesh. Writing requires four float32 weights and four uint32 indices per vertex. For incompatible channels, correct the weights in the original scene, rebuild the form and compare it with your saved copy.
