"""Persist dialogue and native command edits and export verified Unity scene bundles."""
import json
import msvcrt
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from catalog import GameAssets
from editor import atomic
from editor_text import tr
from quest_catalog import display_text, quest_scene_source, scene_data, scene_delimiter, scene_index
from quest_editor import project_file as quest_project_file
from scene_commands import block_text
from stand import BUILD, PROJECTS, export_folder, project_document


def project_file():
    return Path(os.environ.get("SVS_EDITOR_DIALOGUE_PROJECT") or project_document(PROJECTS, "Dialogue", "Диалоги", ".svsdialogue.json"))


def document(path):
    if not path.exists():
        return dict(format=1, build=BUILD, scenes={})
    doc = json.loads(path.read_text("utf-8-sig"))
    if (not isinstance(doc, dict) or doc.get("format") not in (1, 2) or doc.get("build") != BUILD or
            not isinstance(doc.get("scenes"), dict)):
        raise ValueError(tr("Неизвестный формат проекта диалогов.", "Unrecognized dialogue project format."))
    for entry in doc["scenes"].values():
        if (not isinstance(entry, dict) or not isinstance(entry.get("lines"), dict) or
                not isinstance(entry.get("commands", {}), dict) or
                not all(isinstance(v, str) for name in ("lines", "commands") for v in entry.get(name, {}).values())):
            raise ValueError(tr("Не удалось прочитать правки диалогов.", "Could not read the dialogue edits."))
    return doc


def saved_scene(doc, source):
    entry = doc["scenes"].get(source["asset"])
    if entry is None:
        return {}
    if entry.get("sha256") != source["sha256"] or entry.get("pathID") != source["pathID"]:
        raise ValueError(tr("Источник сцены изменился.", "The source scene has changed.") + " " + source["asset"])
    return entry


def edit_count(doc):
    return sum(len(e["lines"]) + len(e.get("commands", {})) for e in doc["scenes"].values())


def load_scene(assets, project, quest, english):
    number, source = quest_scene_source(assets, quest, english, quest_project_file())
    _, obj = assets.asset(source["asset"], "TextAsset")
    doc = document(project)
    entry = saved_scene(doc, source)
    return dict(id=number, source=source, projectPath=str(project), total=edit_count(doc),
                **scene_data(obj.read().m_Script, english, entry.get("lines"), entry.get("commands")))


def merge_changes(stored, original, changes, normalize):
    edits = dict(stored)
    for key, change in changes.items():
        if (key not in original or not isinstance(change, dict) or
                not all(isinstance(change.get(k), str) for k in ("expected", "text"))):
            raise ValueError(tr("Неверная строка сцены.", "Invalid scene row.") + " " + str(key))
        previous = edits.get(key, original[key])
        text = normalize(change["text"])
        if previous != change["expected"] and previous != text:
            raise ValueError(tr("Эта часть сцены изменена в другом окне. Откройте сцену заново.",
                                "This part of the scene changed in another window. Reopen the scene.") + " " + key)
        if text == original[key]:
            edits.pop(key, None)
        else:
            edits[key] = text
    return edits


def save_scene(assets, project, quest, english, request):
    number, source = quest_scene_source(assets, quest, english, quest_project_file())
    if request.get("asset") != source["asset"] or request.get("sha256") != source["sha256"]:
        raise ValueError(tr("Источник сцены изменился.", "The source scene has changed."))
    _, obj = assets.asset(source["asset"], "TextAsset")
    raw = obj.read().m_Script
    delimiter = scene_delimiter(raw)
    native = scene_data(raw, english)
    changes, command_changes = request.get("changes", {}), request.get("commands", {})
    if not isinstance(changes, dict) or not isinstance(command_changes, dict) or not (changes or command_changes):
        raise ValueError(tr("Нет правок для сохранения.", "No scene changes to save."))
    project.parent.mkdir(parents=True, exist_ok=True)
    with project.with_suffix(".lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            doc = document(project)
            entry = saved_scene(doc, source)
            edits = merge_changes(entry.get("lines", {}), {str(r["line"]): r["original"] for r in native["lines"]},
                                  changes, lambda text: display_text(text, delimiter))
            commands = merge_changes(entry.get("commands", {}), {str(r["anchor"]): r["original"] for r in native["blocks"]},
                                     command_changes, block_text)
            rendered = scene_data(raw, english, edits, commands)
            if edits or commands:
                updated = dict(pathID=source["pathID"], sha256=source["sha256"], lines=edits)
                if commands:
                    doc["format"] = 2
                    updated["commands"] = commands
                doc["scenes"][source["asset"]] = updated
            else:
                doc["scenes"].pop(source["asset"], None)
            atomic(project, json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8"))
            return dict(id=number, source=source, projectPath=str(project), total=edit_count(doc), **rendered)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def export_dialogues(assets, project):
    import UnityPy
    doc = document(project)
    if not edit_count(doc):
        raise ValueError(tr("Сначала сохраните правки сцены.", "Save scene changes first."))
    sources = {s["asset"]: (en, s) for (_, en), s in scene_index(assets).items()}
    groups = {}
    for name in doc["scenes"]:
        if name not in sources:
            raise ValueError(tr("Файл связанной сцены не найден", "The linked scene file was not found") + " · " + name)
        english, source = sources[name]
        groups.setdefault(source["bundle"], []).append((english, source))
    directory = export_folder(project.parent / "Экспорт", "Dialogue")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp) / "bundle"
        for relative, scenes in groups.items():
            reader = GameAssets(assets.game, assets.db)
            expected = []
            for english, source in scenes:
                _, obj = reader.asset(source["asset"], "TextAsset")
                text = obj.read()
                raw = text.m_Script
                entry = saved_scene(doc, source)
                edited = scene_data(raw, english, entry.get("lines"), entry.get("commands"))["script"]
                text.m_Script = ("\ufeff" if raw.startswith("\ufeff") else "") + edited
                text.save()
                expected.append((source, text.m_Name, text.m_Script))
            output = stage / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(obj.assets_file.parent.save("lz4"))
            bundle, = UnityPy.load(output.read_bytes()).files.values()
            members = list(bundle.files.values())
            for source, name, script in expected:
                check = members[source["member"]].objects[int(source["pathID"])].read()
                if check.m_Name != name or check.m_Script != script:
                    raise ValueError(tr("Текст в экспортированной сцене не совпал с проектом.",
                                        "The exported scene text does not match the project."))
        stage.rename(target)
    return dict(path=str(target), bundles=sorted(groups), total=edit_count(doc))
