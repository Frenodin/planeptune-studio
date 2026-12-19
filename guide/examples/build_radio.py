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
