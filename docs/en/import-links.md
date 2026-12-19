# Related files

One model can serve several equipment variants. **Related files…** helps you find texture sets, other forms, data tables and nearby files. Each link has an explanation you can use to judge its reliability.

## Trace a material to an image

1. In the [Re;Birth2 browser](import-rebirth2.md), look up `351710/data/GAME200000.pac#2694`. This is `model/chara/051/002.ism2`, Uni’s base form.
2. On the right, click **Related files… → Materials**. Select `hair` and verify the original name `hair_c.dds` and 5,750 triangles. This material is embedded in the model. The ID and size belong to the entire ISM2 file.
3. Click **Show textures**. Find `texture/001/hair_c.tid`. In the tested copy, this is `351710/data/GAME200000.pac#2832`. The material contains a direct DDS reference. The link to the similarly named TID is inferred.
4. Click **Go to file** or press `Enter`. The browser should highlight the image. Click **Image** and check for 1024 × 1024 and DXT1.
5. Press `Alt+←` in the browser to return to the model with the original filter restored.

If the material has no matches, **Show textures** is disabled. Check other materials, the item table and the files next to the model.

## Read the evidence

| Filter | What remains |
|---|---|
| All links | The full list, including multiple links to one file |
| Confirmed | Examples include a form model from a character profile, a portrait at a specified path or an embedded ISM2 material |
| Inferred | Nearby motions and sounds, similar texture names or a compatible part code in a filename |

Check the purpose, number and evidence at the bottom. A sound near a model may fit several actions. A shared folder alone cannot tell you when the game plays a line. Likewise, a weapon code matching a model filename in Action Unleashed, MegaTagmension, Ninja Wars or 4 Goddesses Online calls for a [visual check](import-models.md).

## Find another form or item

- Under **HDD / NEXT**, check the second form’s path. For Uni in this example, it is `model/chara/310/002.ism2`, entry `#9751` in the same archive.
- In **Items**, type `#1123`. Here a number can match a file entry or an item ID in the label. Rifle leads to `model/weapon/101/r_weapon.ism2`. Open the [item catalogue](import-items.md) for prices, restrictions and the icon.
- For **HDD parts**, check the owner and form. Under **Data tables**, look for character and item tables in the first five PC sources.
- For **Animations** and **Audio**, switch back to **All links** if the confirmed list is empty. To leave a single material’s texture filter, change category and return to textures.

**Copy ID** here copies the file address. For an embedded material, it returns the model address. File links are disabled in **Sound banks / Audio and video** mode. Click **All files** to return.

## Where the information comes from

Outfit composition depends on the tables and profile for each title. Embedded ISM2 materials are supported for Re;Birth1–3, VII, Sega Hard Girls, mk2, Victory and ReVerse. Some records contain no mesh of their own. See [tables and nodes](import-data.md) and the [matching rules in the source code](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/gui/ImportLinks.cs).
