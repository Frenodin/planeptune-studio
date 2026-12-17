"""Enemy profiles and attacks actually present in the selected PC client."""
from collections import defaultdict
from pathlib import PurePosixPath

from catalog_names import load_skill_labels
from item_catalog import item_tables


def attack_label(motion):
    family = motion.split("_ATK_", 1)[1]
    if family.startswith("Comb"):
        number = int(family[4:])
        return f"Комбо-навык {number}", f"Combo skill {number}"
    if family.startswith("SpSkill"):
        number = int(family[7:])
        return f"Спецнавык {number}", f"Special skill {number}"
    return {"FirstRapid": ("Быстрая начальная атака", "Rapid opener"),
            "FirstPower": ("Силовая начальная атака", "Power opener"),
            "FirstBreak": ("Пробивающая начальная атака", "Break opener"),
            "ExDrive": ("EXE Drive", "EXE Drive")}[family]


def attack_sequences(branch):
    for field in ("short_range_", "middle_range_", "long_range_", "compulsory_action_", "support_action_"):
        yield from branch["AttackAction"][field]
    for counter in branch["ExceptionAction"]["count_attack_list_"]:
        for field in ("short_range_", "middle_range_", "long_range_", "support_"):
            yield from counter[field]


class CloneOptions:
    def __init__(self, assets):
        enemies = {row["id_"]: row for row in assets.rows("DbCharaEnemy")[1]}
        self.attack_names = {row["action_name_type_"]: row["action_name_"]
                             for row in assets.rows("DbActionName")[1] if "_ATK_" in row["action_name_"]}
        self.labels_ru = {}
        self.labels_en = {}
        for command, motion in self.attack_names.items():
            self.labels_ru[command], self.labels_en[command] = attack_label(motion)
        hero_ids = {row["id_"] for row in assets.rows("DbCharaPlayer")[1]}
        self.hero_labels = load_skill_labels(assets, hero_ids, self.attack_names)
        self.profiles = {}
        self.by_actions = defaultdict(list)
        query = assets.query + "a.asset glob '*/BattleAI/Enemy/*.asset' order by a.asset"
        for row in assets.db.execute(query, ("MonoBehaviour",)):
            path = row[0]
            profile_id = int(PurePosixPath(path).stem)
            if profile_id not in enemies:
                continue
            info, obj = assets.asset(path, "MonoBehaviour")
            commands = {command for branch in obj.read_typetree()["AIList"] for sequence in attack_sequences(branch)
                        for command in sequence["action_name_"]}
            attacks = sorted(commands.intersection(self.attack_names))
            if attacks:
                self.profiles[profile_id] = dict(id=profile_id, attacks=attacks, source=info)
                self.by_actions[enemies[profile_id]["chara_action_id_"]].append(profile_id)
        for group in self.by_actions.values():
            group.sort()
        self.item_ids = sorted(row["id_"] for _, rows in item_tables(assets) for row in rows)

    def for_row(self, kind, row):
        candidates = self.by_actions[row["chara_action_id_"]]
        # Prefer the source's native AI for mobs and the corresponding soldier for heroines.
        preferred = row["id_"] if kind == "enemy" else 3000 + row["id_"]
        profiles = ([preferred] if preferred in candidates else []) + [i for i in candidates if i != preferred]
        reward = dict(exp=row["reward_exp_"], money=row["reward_money_"], discCoins=row["reward_disc_coin_"],
                      item=next((item for item in row["drop_decision_item_num_"] if item), 0))
        ru, en = self.hero_labels[row["id_"]] if kind == "hero" else ({}, {})
        return dict(aiProfiles=profiles, reward=reward, attackLabelsRu=ru, attackLabelsEn=en)
