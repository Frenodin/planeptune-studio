"""Reproducible UnityPy subset for portable Studio. Never edit the vendor install."""
import hashlib
from pathlib import PurePosixPath

SITE = "EditorRuntime/Lib/site-packages/"
CONVERTER = "UnityPy/export/AudioClipConverter.py"
METADATA = "unitypy-1.25.4.dist-info/METADATA"
ORIGINALS = {
    CONVERTER: "9e7faa0728462c3cab784cc614304508771ae34207ee793ed0812d0bd3a43b8c",
    METADATA: "4d7234d61af58963a4832ed71cd26427628cee76a0f3844c7241981500eb6a69",
}
NOTICE = "Notices/UnityPy-Studio.txt"
DESCRIPTION = """Planeptune Studio / UnityPy 1.25.4 (MIT)
Original license and credits in EditorRuntime/Lib/site-packages/unitypy-1.25.4.dist-info.
Studio omits fmod_toolkit, pyfmodex and FMOD binaries. Its UnityPy copy removes
the fmod_toolkit dependency from METADATA and AudioClipConverter.py.
The helper still passes through OGG, WAV and M4A. It does not convert other
Unity AudioClip formats to WAV. Studio reads SvS audio via its CRI tools.
This change applies only to the embedded interpreter.

В этой копии UnityPy исключена зависимость от FMOD. Вспомогательный модуль
AudioClipConverter извлекает OGG, WAV и M4A без перекодирования. Конвертация
прочих Unity AudioClip в WAV недоступна. Для звука SvS редактор читает
архивы CRI отдельно. Установленные на ПК библиотеки не меняются.
"""

def excluded(name):
    parts = PurePosixPath(name.casefold()).parts
    return any(s in {"pyfmodex","fmod_toolkit"} or
               s.startswith(("fmod_toolkit-","pyfmodex-")) and s.endswith(".dist-info")
               for s in parts) or bool(parts and parts[-1].startswith("fmod") and parts[-1].endswith(".dll"))

def transform(name, data):
    if hashlib.sha256(data).hexdigest() != ORIGINALS[name]:
        raise ValueError(f"Review UnityPy source before updating Studio: {name}")
    if name == METADATA:
        out = b"".join(line for line in data.splitlines(True) if line.rstrip() != b"Requires-Dist: fmod_toolkit")
        if out == data:
            raise ValueError("Missing UnityPy dependency declaration")
        return out
    text = data.decode("utf8").replace("\r\n","\n")
    text = text.replace("import fmod_toolkit\n", "# Studio portable variant. See Notices/UnityPy-Studio.txt.\n")
    text = text[:text.index("    return fmod_toolkit.raw_to_wav(")]
    text += '    raise NotImplementedError("Studio supports OGG, WAV and M4A passthrough for Unity AudioClip")\n'
    compile(text, name, "exec")
    return text.encode("utf8")

def check_subset(files):
    extra = [name for name in files if excluded(name)]
    if extra:
        raise ValueError(f"Unexpected audio runtime in Studio: {extra[0]}")
    for path in [NOTICE, *(SITE + key for key in ORIGINALS)]:
        if path not in files:
            raise ValueError(f"Incomplete UnityPy variant: {path}")
