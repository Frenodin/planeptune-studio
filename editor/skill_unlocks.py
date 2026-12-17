"""Hero and level requirements for native skill and EXE unlocks."""
from collections import defaultdict
from copy import deepcopy

from editor_text import tr


def assignable(skill):
    return skill["skill_type_"] in (0, 1, 2, 3, 4) and bool(skill["action_name_"])


class UnlockTable:
    def __init__(self, assets):
        _, rows = assets.rows("DbUnlock")
        self.by_skill = defaultdict(dict)
        self.occupied = {r["id_"] for r in rows}
        self.template = next(r for r in rows if r["type_"] == 0)
        for r in rows:
            if r["type_"] == 0:
                self.by_skill[r["data_id_"]][r["key_chara_id_"]] = r
        self.levels = {}
        for hero in assets.rows("DbCharaPlayer")[1]:
            _, progression = assets.rows(f"DbCharaLevelUp_{hero['status_table_id_']:05}")
            self.levels[hero["id_"]] = {r["id_"] for r in progression}

    def checked(self, skill, changes):
        if not isinstance(changes, dict) or (changes and not assignable(skill)):
            raise ValueError(tr("Эту запись нельзя назначить герою.", "This record cannot be assigned to a hero."))
        stock = self.by_skill[skill["id_"]]
        result = {}
        for key, level in changes.items():
            hero = int(key) if isinstance(key, str) and key.isascii() and key.isdecimal() else -1
            if str(hero) != key or hero not in self.levels:
                raise ValueError(tr("Неизвестный герой.", "Unknown hero."))
            if type(level) is not int or (level != 0 and level not in self.levels[hero]):
                raise ValueError(tr("Уровень отсутствует в таблице роста героя.", "Level is outside this hero's progression."))
            if level != (stock[hero]["key_level_"] if hero in stock else 0):
                result[key] = level
        return result

    def grants(self, skill, changes):
        number = skill["id_"]
        rows = {hero: dict(id=r["id_"], hero=hero, level=r["key_level_"]) for hero, r in self.by_skill[number].items()}
        for key, level in self.checked(skill, changes).items():
            hero = int(key)
            if not level:
                rows.pop(hero)
            elif hero in rows:
                rows[hero]["level"] = level
            else:
                # This build has ten hero IDs (1–10). An unlock ID must keep its meaning in existing saves,
                # even if a different assignment is removed or added later.
                uid = 1_000_000 + number * 10 + hero
                if uid in self.occupied:
                    raise ValueError(tr("Занят ID назначения", "Unlock ID is already in use") + f" #{uid}")
                rows[hero] = dict(id=uid, hero=hero, level=level)
        return sorted(rows.values(), key=lambda r: r["hero"])

    def apply(self, tree, skill_rows, assignments):
        original = tree["datas_"]
        by_id = {r["id_"]: r for r in original}
        for key, changes in assignments.items():
            if not key.isdecimal() or str(int(key)) != key or int(key) not in skill_rows:
                raise ValueError("DbSkill #" + key)
            number = int(key)
            wanted = self.grants(skill_rows[number], changes)
            active_heroes = {grant["hero"] for grant in wanted}
            for hero, old in self.by_skill[number].items():
                if hero not in active_heroes:
                    # Previously learned entries in retail saves refer to this ID. Keep it
                    # resolvable while preventing future grants anywhere in the hero's progression.
                    by_id[old["id_"]] = dict(old, key_level_=max(self.levels[hero])+1)
            for grant in wanted:
                hero, uid = grant["hero"], grant["id"]
                stock = self.by_skill[number].get(hero)
                r = deepcopy(stock or self.template)
                if stock is None:
                    r["extend"] = {k: "" for k in r["extend"]}
                    r["nameOld_"] = ""
                r.update(id_=uid, key_chara_id_=hero, key_level_=grant["level"], data_id_=number)
                by_id[uid] = r
        tree["datas_"] = [by_id[uid] for uid in sorted(by_id)]
