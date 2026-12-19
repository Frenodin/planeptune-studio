# Characters, forms and the hero wizard

**Select character…** reads the supported roster for an edition. Highlight a file to inspect that asset. To create a character, check the name and number in the upper list before opening the wizard.

## Build a separate character

1. In [Megadimension VII](import-vii.md), click **Select character… → #4 · Vert**. The adjacent label lists Base, HDD and NEXT. Selecting a character takes the browser to the first model.
2. Choose **Base** in the form list. Click **Model · 3D** and compare the three forms under **Show**. Vert’s body files use folders `031`, `331` and `333`. In this edition, all three refer to one character.
3. Return to the importer. For a first import, leave **Motion → SvS**. If you want an [outfit or weapon](import-sets.md), select it explicitly on the base form. If transferring a [clip](import-motion.md) to one particular form, make that form your final selection.
4. Click **To hero wizard**. Studio reads the profile, prepares the available form models, validates the skeleton, builds UnityFS bundles and prepares available portraits. Choosing **NEXT** in the list does not limit the entire project to that form.
5. In **Playable character wizard**, check **Name**, **Description**, **Prototype** and a free **ID** from 15 to 99. The number `#4` identifies Vert in VII. The new SvS character needs a separate number. Check other projects and mods for conflicts.
6. Click **Save**, then reopen the saved entry in **Hero project** and verify the assignments. **Export .svsmod** builds the packages. Keep all generated dependencies with the hero definition.

## What the prototype controls

An ordinary draft starts with SvS prototype `#1`. A matching source name alone does not change it. Pick one of the eight base SvS heroes with appropriate actions. For a similar fighting style, compare Vert’s prototype in SvS. **View prototype in 3D** shows the SvS reference character. Inspect the imported models in the importer itself.

| Source profile | What to check in the result |
|---|---|
| Base and HDD | Both forms get prepared models. Motion and skills default to SvS |
| Base only | HDD uses the prototype model. One example is [Uzume in Riders](import-riders.md) |
| HDD only | The prototype provides the base body. White Heart in [Ninja Wars](import-ninja-wars.md) has this profile |
| Base, HDD and NEXT | NEXT gets a separate model. VII has four such profiles |

The prototype supplies base stats, starting equipment, growth and skill unlocks. Some Game Maker and Switch profiles support [importing progression](import-combat.md). This sets a compatible prototype. Before assigning a move set, check whose SvS actions were loaded.

A source profile may lack portraits for some forms. Check the media in the wizard. Voice lines require a separate [audio import and assignment](import-media.md). Selecting a model does not copy an entire voice bank, enemy table, story or combat rules from the source.

## What stays on disk

- Previewing a model or clip does not create a hero record. After **To hero wizard**, the **Heroes** directory may already contain prepared resources and rebuild information under `Heroes/Rebirth`. Closing an unsaved draft leaves those resources available for reuse.
- **Save** writes a project such as `Heroes/<ID>.svshero.json`. Names, forms and their resource references belong together. When moving an editable hero, keep the project and its resources together.
- **Export .svsmod** creates installable packages. Give the manager the full set, including linked models. Return to the source if you need to choose a different outfit or rebuild the model.

## After installation

With the packages and dependencies enabled, the new character joins the reserve when entering a map. Keep the corresponding packages enabled when loading a save with that hero. In free exploration, `Ctrl+M` plays the motion assigned to the current form. In the default cycle starting from HDD, `Ctrl+N` advances to the next form and `Ctrl+Shift+N` returns. Custom routes and NEXT requirements can affect availability.

A visual check of one profile and a successful export do not cover every character in combat. The [compatibility table](import-support.md) distinguishes available workflows from tested examples.
