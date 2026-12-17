"""Read-only course exercises. Never resolve a workspace, save or export a mod."""
from pathlib import Path


def scene_lab(scene, english, request):
    from quest_catalog import scene_data
    first = scene['lines'][0]
    if scene['id'] != 10230 or first['voice'] != '000010230080001':
        raise ValueError('Expected #10230 · 000010230080001')
    blocks = {b['anchor']: b for b in scene['blocks']}
    rows = [dict(id=line['line'], label=f"{line['line']}    {line['speaker']}    {line['text'].replace(chr(10), ' ')}",
                 detail=blocks[line['line']]['text']) for line in scene['lines'] if line['line'] in blocks]
    if 'anchor' not in request:
        return dict(rows=rows, delimiter=scene['delimiter'])
    key, d = first['line'], scene['delimiter']
    expected = f"eWAIT_TIME{d}0.5{d}\neRUN{d}"
    if request['anchor'] != key or request.get('pause') != expected:
        return dict(ok=False)
    edit = blocks[key]['text'] + '\n' + expected
    updated = scene_data(scene['script'], english, commands={str(key): edit})
    before = scene['script'].splitlines()
    after = updated['script'].splitlines()
    valid = (after == before[:key-1] + expected.splitlines() + before[key-1:] and
             updated['lines'] == [dict(line, scriptLine=line['scriptLine']+2) for line in scene['lines']])
    return dict(ok=valid, start=key, end=updated['lines'][0]['scriptLine'])


def costumes(people):
    rows = []
    for hero in people:
        for item in hero.get('gear', {}).get('costume', []):
            hero_id = int(hero['id'])
            rows.append(dict(id=item['id'], label=f"#{item['id']}    {item['name']}    ·    #{hero_id}",
                             detail=item['mesh']+'\n'+item['textureRoot'],
                             target=(hero_id == 1 and item['id'] == 1930 and item['textureSet'] == 2
                                     and hero['forms']['normal'] == item['mesh']
                                     and item['textureRoot'].endswith('/002/'))))
    if sum(row['target'] for row in rows) != 1:
        raise ValueError('Re;Birth2 · #1930 · 002')
    return dict(rows=rows)


def command(game, binary, request):
    if request['lab'] == 'costume':
        from donor_people import roster
        return costumes(roster(Path(request['root']), binary / 'svs-mod-manager.exe', 2))
    if request['lab'] == 'pause':
        from catalog import game_assets
        from quest_catalog import read_scene
        english = request['english']
        with game_assets(game) as assets:
            return scene_lab(read_scene(assets, 1230, english), english, request)
    raise ValueError('Unknown lab')
