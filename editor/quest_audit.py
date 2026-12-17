"""Static first-run analysis of saved SvS quest and request conditions."""
from collections import defaultdict, deque
import json
import operator

from editor_text import tr
from quest_catalog import TABLES, QUEST_TEXT, ORDER_TEXT, REQUIRE_TYPES, OPERATORS
from quest_editor import document, patched_row, _validate_links
from workspace import BUILD, documents

OPS = (None, operator.eq, operator.ne, operator.lt, operator.le, operator.gt, operator.ge)
INVERT = (0, 2, 1, 6, 5, 4, 3)
FLAGS = {2, 3, 4, 5, 6, 13, 14, 15, 16}
QUESTS = {3, 4, 5, 13, 14}
COMPLETION = {5, 14}


def feasible(kind, comparisons):
    """Integer interval and excluded points. Do not enumerate save values."""
    low = -(2**63) if kind in (1, 12) else 0
    high = 1 if kind in FLAGS else 100 if kind == 11 else 2**63-1
    excluded = set()
    for op, value in comparisons:
        if op == 2:
            excluded.add(value)
        if op in (1, 5, 6):
            low = max(low, value + (op == 5))
        if op in (1, 3, 4):
            high = min(high, value - (op == 3))
    return high-low+1 > sum(low <= x <= high for x in excluded)


def rules(row):
    if "event_" in row:
        event = row["event_"]
        for i, rule in enumerate(event["occur_"]["require_"], 1):
            yield tr("Условие ", "Requirement ")+str(i), rule, False
        trigger = event["locate_"]
        if trigger["timing_"] == 7:
            yield tr("Событие завершения", "Completion trigger"), dict(
                type_=5, target_=trigger["data_"][0], func_=1, data_=1), False
    else:
        yield tr("Начало", "Start"), row["start_timing_require_"], False
        # The request must still be available at start. Ending on its own
        # completion is normal and never a positive prerequisite.
        yield tr("Конец доступности", "Availability ends"), row["end_timing_require_"], True


def path_to(edges, start, goals):
    parents, queue = {start: None}, deque([start])
    while queue:
        node = queue.popleft()
        for nxt in edges[node]:
            if nxt in goals:
                path = [nxt]
                while node is not None:
                    path.append(node)
                    node = parents[node]
                return path[::-1]
            if nxt not in parents:
                parents[nxt] = node
                queue.append(nxt)
    return []


def analyze(rows, errors=None, warnings=None):
    if warnings is None:
        warnings = {}
    """Positive edges mean a start or completion must already have happened."""
    issues = {n: ("invalid", [n], reason) for n, reason in (errors or {}).items()}
    edges = {n: {} for n in rows}
    forbidden, labels = defaultdict(set), defaultdict(list)
    for n, row in rows.items():
        constraints = defaultdict(list)
        for label, rule, end in rules(row):
            kind, target, op, value = (rule[k] for k in ("type_", "target_", "func_", "data_"))
            if not kind or not op:
                continue
            desc = label+" · "+tr(*REQUIRE_TYPES[kind])+f" #{target} {OPERATORS[op]} {value}"
            labels[n].append(desc)
            if end:
                op = INVERT[op]
            constraints[kind, target].append((op, value))
            if kind not in QUESTS:
                continue
            if target not in rows or ("order_type_" in rows[target]) != (kind in (13, 14)):
                if OPS[op](0, value):
                    warnings[n] = ("warning", [n, target], desc)
                else:
                    issues[n] = ("missing", [n, target], desc)
                continue
            if not OPS[op](0, value) and OPS[op](1, value):
                if target not in edges[n] or kind in COMPLETION:
                    edges[n][target] = kind
            elif kind in COMPLETION and not OPS[op](1, value) and OPS[op](0, value):
                forbidden[n].add(target)
        if any(not feasible(kind, checks) for (kind, _), checks in constraints.items()):
            issues.setdefault(n, ("impossible", [n], "\n".join(labels[n])))

    # Kahn elimination finds the whole region dependent on a cycle. Only
    # nodes with a path back to themselves belong to the cycle proper.
    parents = defaultdict(list)
    pending = {n:len(deps) for n,deps in edges.items()}
    for n, deps in edges.items():
        for dep in deps:
            parents[dep].append(n)
    ready = deque(n for n, count in pending.items() if not count)
    while ready:
        for parent in parents[ready.popleft()]:
            pending[parent] -= 1
            if pending[parent] == 0:
                ready.append(parent)
    for n, count in pending.items():
        if count:
            cycle = path_to(edges, n, {n})
            if cycle:
                issues[n] = ("cycle", cycle, "\n".join(labels[n]))
    # A completion excluded at start can also be mandatory *indirectly*.
    # An acceptance/availability edge alone never proves completion.
    completed = {n: {t for t,k in deps.items() if k in COMPLETION} for n,deps in edges.items()}
    for n, excluded in forbidden.items():
        if n not in issues:
            conflict = path_to(completed, n, excluded)
            if conflict:
                issues[n] = ("impossible", conflict, "\n".join(labels[n]))
    queue = deque(sorted(issues))
    while queue:
        child = queue.popleft()
        for parent in parents[child]:
            if parent in issues:
                continue
            path = [parent] + issues[child][1]
            first = next(t for t in path[1:] if issues[t][0] != "blocked")
            issues[parent] = ("blocked", path, tr("Первое препятствие", "First blocker")+f" · #{first}")
            queue.append(parent)
    return issues, edges, labels


def load(assets, files):
    rows, names, sources, custom, errors = {}, {}, {}, set(), {}
    native = {}
    for table in TABLES:
        source, records = assets.rows(table)
        order = table == "DbTweetOrder"
        text = {r["id_"]:tr(r["jpText_"], r["enText_"]).strip()
                for r in assets.rows(ORDER_TEXT if order else QUEST_TEXT)[1]}
        for row in records:
            n = row["id_"]
            if n in rows:
                raise ValueError(f"{table} #{n}")
            rows[n] = row
            names[n] = text.get(row["title_id_" if order else "name_id_"], "") or table
            sources[n] = table
            native[n] = source
    items = set()
    for key, path in files:
        if not key.lower().endswith(".svsdata.json"):
            continue
        data = json.loads(path.read_bytes())
        if data.get("format") != 1 or data.get("build") != BUILD:
            raise ValueError(key)
        for ref, edit in data["changes"].items():
            if ref.startswith("item/"):
                items.add(int(ref[5:]))
            if not ref.startswith("story/"):
                continue
            n = int(ref[6:])
            if n in rows:
                raise ValueError(f"{key} · #{n}")
            values = edit["fields"]
            prev = values.get("previous", 0)
            if isinstance(prev, str) and prev.isascii() and prev.isdecimal():
                prev = int(prev)
            if type(prev) is not int or prev < 0:
                raise ValueError(f"{key} · #{n} · previous")
            ruleset = [dict(type_=5, target_=prev, func_=1, data_=1)] if prev else []
            rows[n] = dict(event_=dict(occur_=dict(require_=ruleset), locate_=dict(timing_=2)))
            names[n], sources[n] = values.get("name") or ref, key
            custom.add(n)
    seen = set()
    for key, path in files:
        if not key.lower().endswith(".svsquests.json"):
            continue
        for num, edit in document(path)["quests"].items():
            n = int(num)
            if n not in native or n in seen:
                raise ValueError(tr("Неизвестный или повторный квест", "Unknown or duplicate quest")+f" #{n} · {key}")
            seen.add(n)
            sources[n] += " · "+key
            before = rows[n]
            try:
                rows[n] = patched_row(native[n], before, edit)
                _validate_links(assets, before, rows[n], dict(story=custom, item=items))
            except ValueError as exc:
                errors[n] = str(exc)
    return rows, names, sources, custom, errors


def audit(assets, root):
    rows, names, sources, custom, errors = load(assets, list(documents(root)))
    warnings = {}
    issues, edges, labels = analyze(rows, errors, warnings)
    captions = {
        "cycle": tr("Обязательный цикл", "Mandatory cycle"),
        "missing": tr("Нет нужной записи", "Missing prerequisite"),
        "invalid": tr("Ошибка записи", "Invalid record"),
        "impossible": tr("Невыполнимое условие", "Impossible requirement"),
        "blocked": tr("Недостижимая ветка", "Unreachable branch"),
        "warning": tr("Проверьте ссылку", "Check reference"),
        "repeat": tr("Повторяемый квест", "Repeatable quest"),
        "ok": tr("Без явных препятствий", "No known blocker")}
    entries = []
    for n, row in rows.items():
        repeat = row.get("possible_count_", 1) != 1
        code, path, reason = issues.get(n, warnings.get(n, ("repeat" if repeat else "ok", [n], "")))
        if n in issues and n in warnings:
            reason += "\n"+captions["warning"]+" · "+warnings[n][2]
        entries.append(dict(id=n, title=names[n], source=sources[n], custom=n in custom,
                            repeat=repeat, count=row.get("possible_count_", 1), code=code, status=captions[code],
                            path=path, requires=list(edges[n]), conditions=labels[n], reason=reason))
    entries.sort(key=lambda r: (list(captions).index(r["code"]), r["id"]))
    return dict(entries=entries, errors=len(issues), total=len(rows),
                warnings=len(warnings), repeats=sum(r["repeat"] for r in entries))
