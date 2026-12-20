"""Hyperdevotion Noire expression-loop records, SyncToy markers and EXI2 banks."""
import math
import re
from struct import iter_unpack
from uuid import UUID

from donor_gbin import require
from donor_legacy_data import indexed
from donor_structured import fields, record


_EXL = re.compile(r"[^#@]+\.pck/exprLoop\.exl#\d+", re.I)
_SYNC = re.compile(r"(?:[^#@]+/)?SyncToy_([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})\.dat", re.I)
_EXI = re.compile(r"([^#@]+\.pck/[^/#@]+\.exi#\d+)(?:@model/(\d{1,5})\.exi)?", re.I)


def is_exi(name):
    return bool(_EXI.fullmatch(name))


def supported(name):
    return bool(_EXL.fullmatch(name) or _SYNC.fullmatch(name) or ("@" not in name and is_exi(name)))


def _expression(raw, base):
    # 8 and 9 also occur in packs with no AMB entries. Preserve the values
    # rather than treating them as links into the surrounding archive.
    require(len(raw) == 6*16, "EXL size")
    for slot, (first, word, a, b) in enumerate(iter_unpack("<iIff", raw)):
        require(math.isfinite(a) and math.isfinite(b), "EXL value")
        values = dict(slot=slot, int0=first, word1=word, float2=a, float3=b)
        yield record(slot, "EXL", base+16*slot, f"[{slot}]   {first}   ·   {word}   ·   {a:g}   ·   {b:g}", fields(values))


def _select(source, archive, name, index):
    from donor_noire_exi import bank
    match = _EXI.fullmatch(name)
    require(source.game == 11 and match, "Noire EXI2 entry")
    items = bank(source, archive, match[1], index)
    ordinal = int(match[2]) if match[2] is not None else None
    require(ordinal is None or ordinal < len(items.objects), "EXI2 object index")
    return items, ordinal


def data_rows(source, archive, name, index):
    require(source.game == 11 and supported(name), "Noire data entry")
    if is_exi(name):
        return _select(source, archive, name, index)[0].rows()
    raw, base = indexed(source, archive, name, index)
    if _EXL.fullmatch(name):
        return _expression(raw, base)
    require(len(raw) == 16, "SyncToy GUID size")
    value = UUID(bytes_le=raw)
    expected = UUID(_SYNC.fullmatch(name)[1])
    require(value == expected, "SyncToy GUID mismatch")
    return iter((record(0, "SyncToy", base, str(value), fields(dict(guid=str(value), bytesLE=raw.hex()))),))


def model(source, archive, name, index):
    items, ordinal = _select(source, archive, name, index)
    return items.scene(ordinal, True)


def slots(source, archive, name, index):
    items, ordinal = _select(source, archive, name, index)
    return items.scene(ordinal, False)


def image(source, archive, name, index, level=0, info=None, layer=0):
    items, ordinal = _select(source, archive, name, index)
    require(ordinal is None, "Select an EXI2 bank for texture layers")
    return items.image(layer, level, info)
