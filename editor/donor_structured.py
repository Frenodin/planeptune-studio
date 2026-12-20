"""Data viewer entry point for indexed Unity, UE4 and earlier spinoffs."""
import json


def record(key, kind, pos, title, details, link=None):
    line = dict(key=str(key), kind=kind, offset=pos, text=title, fields=details)
    if link:
        line["link"] = link
    return line


def fields(obj):
    """Keep nested arrays intact and each top-level property on its own line."""
    def value(v):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"), default=binary)

    def binary(v):
        if isinstance(v, (bytes, bytearray)):
            return v.hex()
        raise TypeError(type(v).__name__)

    if not isinstance(obj, dict):
        return value(obj)
    return "\n".join(f"{k} = {value(v)}" for k, v in obj.items())


def data_rows(source, archive, name, index):
    if source.game in (6, 7, 18, 19):
        from donor_unity_data import unity_rows
        return unity_rows(source, archive, name, index)
    if source.game == 13:
        from donor_ue_data import ue_rows
        return ue_rows(source, archive, name, index)
    if source.game in (8, 9, 10, 11):
        from donor_legacy_data import legacy_rows
        return legacy_rows(source, archive, name, index)
    raise ValueError("Source")
