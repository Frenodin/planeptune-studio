"""Read the character tables and resolve their game assets in the indexed PC build."""
import base64
import hashlib
import io
import json
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing, contextmanager
from functools import cached_property
from pathlib import PurePosixPath

from editor_text import tr
from steam_11797782 import STOCK
from stand import RESOURCE_CACHE, BUILD, DATA, MOD, TOOLS, PORTABLE


# Steam 11797782. Verified against the patch history and Unity object and alias tables.
# Exact indexed digest -> localized digest. Never trust a new file by name alone.
LOCALIZED_TALK = {
    "neptunia-sisters-vs-sisters_Data/StreamingAssets/aa/StandaloneWindows64/event_talk__platform_pc_assets_all.bundle": (
        "0fa5bbacb0d62b8d0b79a3f16e95328abef6c049f2781bdec17c3b689f7f2ee7",
        "f344652611d48510578d50eaebd59c39ca4d9ae3afa41220bd4cd545890c9658",
    ),
    "neptunia-sisters-vs-sisters_Data/StreamingAssets/aa/StandaloneWindows64/event_talk_cn_assets_all.bundle": (
        "14942ed46f72c5a99228513a569c1e437032901df4149d3aabe4cc59e66ea24f",
        "9285a7a3f4454167b079fd3d6067d1494acac6e606bb3d940064ffdcfc366493",
    ),
    "neptunia-sisters-vs-sisters_Data/StreamingAssets/aa/StandaloneWindows64/event_talk_debug_assets_all.bundle": (
        "7cc86e25ccec22484ab7611399b432773c48fb087f30b534ca631455e8de30fa",
        "5f4c948ccfe490c9c29e7bcea4c7b3d8ed1afee4802e9bdadd769e50e7a39a49",
    ),
    "neptunia-sisters-vs-sisters_Data/StreamingAssets/aa/StandaloneWindows64/event_talk_en_assets_all.bundle": (
        "0e78328cd335564ea4d7ad5e876690a966e84609b53e79e1abd957ae5ec34cdb",
        "a443b745cfeba91d32f52c9402a6d013c4817464cfa572e1b9b9cc36446ed881",
    ),
}


def localized_bundle(relative, expected, actual):
    return BUILD == "11797782" and LOCALIZED_TALK.get(relative) == (expected, actual)


def supported_variant(relative, expected, actual):
    return localized_bundle(relative, expected, actual) or (
        BUILD == "11797782" and STOCK.get(relative) == (expected, actual))


def unknown_bundle(relative, actual):
    return ValueError(tr(
        f"Неизвестная версия файла · {relative}\nSHA-256 {actual}\n"
        f"Нужна сборка Steam {BUILD}. Сохраните копию модов и проверьте файлы игры в Steam. "
        "Если ошибка останется, сообщите имя файла и SHA-256.",
        f"Unknown file version · {relative}\nSHA-256 {actual}\n"
        f"Expected Steam build {BUILD}. Back up your mods and verify game files in Steam. "
        "If the issue persists, report the file name and SHA-256."))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def game_assets(game):
    fingerprint = json.loads((MOD / "SDK/1.0.0/Core/supported-build.json").read_text("utf-8-sig"))
    if (fingerprint["build"] != BUILD or sha(game / "GameAssembly.dll") != fingerprint["gameAssembly"]
            or sha(game / DATA / "il2cpp_data/Metadata/global-metadata.dat") != fingerprint["metadata"]):
        raise ValueError(tr("Исполняемый модуль и метаданные клиента должны соответствовать Steam ",
                            "GameAssembly and the game metadata must match Steam build ") + BUILD)
    tools_path = str(TOOLS)
    if tools_path not in sys.path:
        sys.path.insert(0, tools_path)
    if PORTABLE:
        from local_cache import ensure,current_index
        ensure(game)
    tables = current_index() if PORTABLE else RESOURCE_CACHE / "index.sqlite"
    with closing(sqlite3.connect(tables.as_uri() + "?mode=ro", uri=True)) as db:
        yield GameAssets(game, db)


class GameAssets:
    query = (
        "select distinct a.asset,c.path,c.sha256,a.member,a.path_id from aliases a "
        "join containers c on c.id=a.c join objects o on o.c=a.c and o.member=a.member "
        "and o.path_id=a.path_id where a.file_id=0 and o.type=? and "
    )

    def __init__(self, game, db):
        self.portable=PORTABLE
        self.game = game
        self.db = db
        self.verified = set()
        self.bundles = {}
        self.tables = {}
        self.guides = {}

    @staticmethod
    def info(row):
        asset, bundle, checksum, member, pid = row
        return dict(asset=asset, bundle=bundle, sha256=checksum, member=member, pathID=str(pid))

    def checked_bundle(self, relative, checksum):
        path = self.game / relative
        if path not in self.verified:
            actual = sha(path)
            if actual != checksum and not supported_variant(relative, checksum, actual):
                raise unknown_bundle(relative, actual)
            self.verified.add(path)
        return path

    def asset(self, suffix, kind, decode=True):
        if suffix.startswith("Assets/"):
            matches = self.db.execute(self.query + "a.asset=?", (kind, suffix)).fetchall()
        else:
            ending = "/" + suffix
            matches = self.db.execute(self.query + "substr(a.asset,-length(?))=?",
                                      (kind, ending, ending)).fetchall()
        if len(matches) != 1:
            raise ValueError(tr(f"Ожидался один источник {suffix} в индексе {BUILD}, найдено {len(matches)}",
                                f"Expected one source for {suffix} in build {BUILD}, found {len(matches)}"))
        info = self.info(matches[0])
        path = self.checked_bundle(info["bundle"], info["sha256"])
        if not decode:
            return info
        member = self.open_bundle(path)[info["member"]]
        return info, member.objects[int(info["pathID"])]

    def open_bundle(self, path):
        import UnityPy
        if path not in self.bundles:
            outer, = UnityPy.load(str(path)).files.values()
            self.bundles[path] = list(outer.files.values()) if hasattr(outer, "files") else [outer]
        return self.bundles[path]

    def rows(self, name):
        if name not in self.tables:
            info, obj = self.asset(name + ".asset", "MonoBehaviour")
            self.tables[name] = info, obj.read_typetree()["datas_"]
        return self.tables[name]

    @cached_property
    def character_prefabs(self):
        models = defaultdict(list)
        for row in self.db.execute(self.query + "a.asset glob '*/Prefab/C*.prefab'", ("GameObject",)):
            models[PurePosixPath(row[0]).stem].append(self.info(row))
        return models

    @cached_property
    def equipment_models(self):
        models = {}
        query = self.query + ("a.asset glob '*/Model/*/Prefab/[CWA]*.prefab' and a.asset not like '%/Language/%' "
                              "order by (a.asset like '%/Patch/%') desc, (a.asset like '%/Additional/%'), a.asset desc")
        for row in self.db.execute(query, ("GameObject",)):
            key = PurePosixPath(row[0]).stem
            if key not in models and (self.game / row[1]).is_file():
                models[key] = self.info(row)
        return models

    @cached_property
    def names(self):
        from catalog_names import load_names
        return load_names(self, self.rows("DbCharaPlayer")[1], self.rows("DbCharaEnemy")[1])

    @cached_property
    def clone_options(self):
        from clone_options import CloneOptions
        return CloneOptions(self)

    @cached_property
    def story_events(self):
        _, table = self.asset("Language/MULTI/Game/PC/Database/StrQuest.asset", "MonoBehaviour")
        titles = {r["id_"]: r for r in table.read_typetree()["datas_"]}
        events = {}
        for quest in self.rows("DbQuestMain")[1]:
            scene = quest["event_"]["event_id_"]
            if scene:
                title = titles[quest["name_id_"]]
                events[quest["id_"]] = dict(questId=quest["id_"], sceneId=scene,
                                            name=title["jpText_"].strip(), en=title["enText_"].strip())
        return events

    def character(self, kind, source, index, row):
        model, color = row["base_model_num_"], row["base_color_num_"]
        key = f"C{model:04}_{color:03}"
        candidates = self.character_prefabs.get(key, [])
        base = [match for match in candidates if "/Language/" not in match["asset"]]
        prefab = base[0] if len(base) == 1 else None
        variants = [m for m in candidates if m != prefab]
        if kind == "hero" and prefab is not None:
            transformed = row["trans_model_num_"]
            hdd_key = f"C{transformed:04}_{row['trans_color_num_']:03}"
            if transformed and hdd_key != key:
                prefab = dict(prefab, role="normal", modelId=model)
                variants.extend(dict(asset, role="hdd", modelId=transformed) for asset in self.character_prefabs.get(hdd_key, []))
        return dict(kind=kind, id=row["id_"], rowIndex=index, nameId=row["name_id_"], **self.names[kind, row["id_"]],
                    level=row["level_"], stats={k.rstrip("_"): v for k, v in row["param_"].items()},
                    model=model, color=color, modelKey=key, scalePercent=row["size_adjust_"], motion=row["base_motion_parameter_name_"],
                    actions=row["chara_action_id_"], weapon=row["equip_weapon_"], costume=row["equip_costume_"],
                    armor=row["equip_armor_"], source=source, prefab=prefab,
                    prefabVariants=variants, **self.clone_options.for_row(kind, row))

    def portrait(self, hero, max_size):
        _, texture = self.asset("Status_" + hero["base_icon_key_name_"] + ".png", "Texture2D")
        pic = texture.read().image.convert("RGBA")
        bounds = pic.getchannel("A").getbbox()
        if bounds:
            pic = pic.crop(bounds)
        pic.thumbnail((max_size, max_size))
        output = io.BytesIO()
        pic.save(output, "PNG")
        return base64.b64encode(output.getvalue()).decode("ascii")

    @cached_property
    def enemy_portraits(self):
        from enemy_portraits import ATLAS, COLUMNS, TILE, Image
        portraits = {}
        with Image.open(ATLAS) as atlas:
            for i, key in enumerate(atlas.info["models"].split()):
                x, y = i % COLUMNS*TILE, i // COLUMNS*TILE
                with io.BytesIO() as output:
                    atlas.crop((x,y,x+TILE,y+TILE)).save(output, "PNG")
                    portraits[key] = base64.b64encode(output.getvalue()).decode("ascii")
        return portraits


def character_catalog(game, scenario=None, include_items=False, include_skills=False, include_quests=False, quest_project=None):
    with game_assets(game) as assets:
        player_source, heroes = assets.rows("DbCharaPlayer")
        enemy_source, enemies = assets.rows("DbCharaEnemy")
        records = []
        for kind, source, rows in (("hero", player_source, heroes), ("enemy", enemy_source, enemies)):
            for index, row in enumerate(rows):
                record = assets.character(kind, source, index, row)
                if kind == "hero":
                    record["portrait"] = assets.portrait(row, 160)
                    record["menuPortraitKey"] = row["base_icon_key_name_"]
                else:
                    record["portrait"] = assets.enemy_portraits[record["modelKey"]]
                records.append(record)
        result = dict(build=BUILD, records=records)
        if include_items:
            from item_catalog import add_items
            add_items(assets, result)
        if include_skills:
            from skill_editor import add_skills
            add_skills(assets, result)
        if include_quests:
            from quest_catalog import add_quests
            add_quests(assets, result, quest_project)
        if scenario is not None:
            try:
                result["scenario"] = scenario(assets)
            except Exception as exc:
                result["scenarioError"] = str(exc) or tr("Не удалось прочитать список встреч.", "Could not read the encounter list.")
        return result
