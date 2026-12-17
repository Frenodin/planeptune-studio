"""Generate one sample graph next to this file without overwriting user work."""
from pathlib import Path
from planeptune import Scenario


def build():
    graph = Scenario()
    graph.when("loss", "heal", 25, hp=50, seconds=1, limit=1)
    return graph


if __name__ == "__main__":
    path = Path(__file__).with_suffix(".svslogic.json")
    if path.exists():
        raise SystemExit(f"File already exists / Файл уже есть: {path}")
    graph = build()
    graph.save(path)
    if Scenario.load(path).rows != graph.rows:
        raise ValueError("Scenario round trip failed")
    print(path)
