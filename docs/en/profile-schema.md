# Add settings to your own mod

Build `guide.radio`, a teaching package with three controls. The manager will validate the duration, store a switch and select a position independently for each profile. This package contains just a data schema. To display anything in the game, your own module must read those values.

## Describe the fields

[Download radio.json](../wiki/examples/radio.json)

Create an empty folder and save `radio.json` there as UTF-8 without a BOM. Supply labels in both languages. Keys and choice values stay the same when you switch the interface language.

```json
{
  "format": 1,
  "fields": [
    {
      "key": "captions",
      "ru": "Показывать подписи",
      "en": "Show captions",
      "kind": "bool"
    },
    {
      "key": "duration",
      "ru": "Длительность, с",
      "en": "Duration in seconds",
      "kind": "int",
      "min": 1,
      "max": 15
    },
    {
      "key": "corner",
      "ru": "Положение",
      "en": "Position",
      "kind": "choice",
      "choices": ["left", "right"]
    }
  ],
  "values": {
    "captions": true,
    "duration": 4,
    "corner": "left"
  }
}
```

| Part | Requirement |
| --- | --- |
| `format` and `fields` | Version 1 with 1–32 fields |
| `key` | Start with an ASCII letter. Use ASCII letters, digits, hyphens or underscores, up to 48 characters total. Keys must be unique regardless of case |
| `ru` and `en` | Both labels are required, up to 80 characters each |
| `bool` | A boolean `true` or `false` without quotes |
| `int` | An integer between the required `min` and `max` inclusive |
| `choice` | 2–32 distinct options. Each is a code of up to 48 ASCII letters, digits, hyphens and underscores |
| `values` | One default per field key. Use one of the listed codes as a choice default |

Remove unknown fields. Omit choices for switches and integers. Omit numeric bounds for choices.

## Assemble a minimal archive

[Download build_radio.py](../wiki/examples/build_radio.py)

This exercise requires Python 3. Save the following file as `build_radio.py` in the same folder. It builds a format 1 package for game build `11797782`. The settings file is named after the mod ID and uses the `metadata` type.

```python
from pathlib import Path
import hashlib, json, zipfile

mod_id = 'guide.radio'
path = f'BepInEx/plugins/StudioSettings/{mod_id}.svssettings.json'
data = Path('radio.json').read_bytes()
json.loads(data.decode('utf-8'))
manifest = {
    'format': 1, 'id': mod_id, 'version': '1.0.0',
    'game_build': '11797782', 'sdk_api': 1,
    'dependencies': [], 'conflicts': [],
    'files': [{
        'path': path, 'kind': 'metadata', 'size': len(data),
        'sha256': hashlib.sha256(data).hexdigest()
    }]
}
with zipfile.ZipFile('guide.radio-1.0.0.svsmod', 'x', zipfile.ZIP_STORED) as z:
    z.writestr('manifest.json', json.dumps(manifest))
    z.writestr('payload/' + path, data)
```

From a terminal in the example folder run `py -3 build_radio.py`. It creates `guide.radio-1.0.0.svsmod` and stops if that file already exists. Use another empty folder to repeat the exercise. For a new release, update both the manifest version and the archive name.

## Test the form

1. Use the [library](library.md) to import the archive into a separate `Radio` profile. Find `guide.radio` under **Mods** and click **Mod settings…**.
2. Confirm that captions are checked, duration is 4 and position is `left`. Enter 20 and try to save. A prompt should show the valid range of 1–15.
3. Enter 8, choose `right` and save. Reopen the form. Both values persisted in the verified example.
4. Click **Defaults**. Until you save, **Cancel** will keep your previous choices. Check that the same package opens with its original settings in another fresh profile.

## Read the values from a mod

After deploying the selected profile, look for `BepInEx/plugins/StudioSettings/guide.radio.svssettings.json` on the stand. Your code reads the `values` section of this file. The archive retains the author’s defaults. Keep the schema limited to public settings. Leave out passwords and personal paths.

If the button is disabled, check that the release belongs to the profile. Confirm the archive contains exactly one schema at the expected path and passes [manager verification](commands.md). For a functional mod, add your own resources and define how each key is used. See also [profile settings and saves](profiles-data.md).
