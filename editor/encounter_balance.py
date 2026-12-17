"""Encounter-specific multipliers are applied to a copy at export, never to the saved base row."""
from editor_text import tr

def number(n,lo,hi):
    return type(n) is int and lo<=n<=hi

def adjust(member,rule):
    if rule is None:return member
    if not isinstance(rule,dict) or set(rule)!={"hp","attack","defense","level","perLevel"} or not (
            all(number(rule[k],1,500) for k in ("hp","attack","defense")) and number(rule["level"],0,99)
            and number(rule["perLevel"],0,25)):
        raise ValueError(tr("Проверьте параметры сложности.","Check difficulty settings."))
    factor=max(1,100+(rule["level"]-member["level"])*rule["perLevel"]) if rule["level"] else 100
    stats=member["stats"].copy()
    for key,field in (("hp","hp"),("str","attack"),("int","attack"),("vit","defense"),("men","defense")):
        v=stats[key]
        new=max(1 if v else 0,(v*rule[field]*factor+5000)//10000)
        if new>2147483647:raise ValueError(tr("Слишком высокое значение ","Value too high for ")+key)
        stats[key]=new
    return dict(member,stats=stats,level=rule["level"] or member["level"])

def rewards(enemies,rule):
    fields=("exp","money","discCoins")
    if rule is None:return enemies
    if not isinstance(rule,dict) or set(rule)!=set(fields) or not all(number(rule[k],0,1000) for k in fields):
        raise ValueError(tr("Проверьте проценты наград.","Check reward rates."))
    result=[dict(e,reward=dict(e["reward"],**{k:(e["reward"][k]*rule[k]+50)//100 for k in fields})) for e in enemies]
    if any(sum(e["reward"][k] for e in result)>2147483647 for k in fields):
        raise ValueError(tr("Превышен лимит наград.","Reward limit exceeded."))
    return result

def validate_rules(rows):
    if rows is None:return
    from planeptune import check
    try:check(rows)
    except ValueError as exc:
        raise ValueError(tr("Проверьте правила, их входы и число узлов (до 12).",str(exc))) from exc
