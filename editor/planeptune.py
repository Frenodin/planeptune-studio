"""Planeptune Studio scenario API v1. Python 3.9+, standard library only."""
import copy
import json
import os
from pathlib import Path
import tempfile

EVENTS = ("timer", "loss", "gain")
ACTIONS = ("heal", "drain", "set")
FORMAT = "svslogic-v1"


def check(rows):
    if not isinstance(rows, list) or len(rows) > 12:
        raise ValueError("Expected up to 12 rules")
    sizes = dict(signal=(0, 2), hp=(1, 100), action=(0, 2), amount=(1, 100), seconds=(1, 600), limit=(1, 99))
    for i, row in enumerate(rows):
        limits = dict(sizes, after=(0, i))
        if not isinstance(row, dict) or set(row) != set(limits) or not all(
                type(row[k]) is int and lo <= row[k] <= hi for k, (lo, hi) in limits.items()):
            raise ValueError(f"Invalid rule #{i+1}")
    return rows


class Scenario:
    """Build an ordered graph, store it, or attach a copy to one encounter member."""
    def __init__(self, rows=None):
        self.rows = check(copy.deepcopy([] if rows is None else rows))

    def when(self, event, action, amount, *, hp=100, after=0, seconds=1, limit=1):
        row = dict(signal=EVENTS.index(event), action=ACTIONS.index(action), amount=amount,
                   hp=hp, after=after, seconds=seconds, limit=limit)
        check(self.rows+[row])
        self.rows.append(row)
        return len(self.rows)

    def attach(self, project, clone, *, battle=None):
        result = copy.deepcopy(project)
        groups = result["encounters"] if result["format"] == 5 else [result]
        matches = [e for g in groups if battle is None or g["battle"] == battle
                   for e in g["enemies"] if e["id"] == clone]
        if len(matches) != 1:
            raise ValueError("Expected exactly one matching clone")
        matches[0]["rules"] = copy.deepcopy(check(self.rows))
        return result

    @classmethod
    def load(cls, path):
        with Path(path).open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("Too large")
        raw = json.loads(data)
        if not isinstance(raw,dict) or set(raw) != {"format", "rules"} or raw["format"] != FORMAT:
            raise ValueError("Invalid scenario")
        return cls(check(raw["rules"]))

    def save(self, path):
        path = Path(path)
        if not path.name.lower().endswith(".svslogic.json"):
            raise ValueError("Expected .svslogic.json")
        data = json.dumps(dict(format=FORMAT, rules=check(self.rows)), indent=2)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            name = Path(temp.name)
        try:
            name.write_text(data, encoding="utf-8")
            os.replace(name, path)
        finally:
            name.unlink(missing_ok=True)
