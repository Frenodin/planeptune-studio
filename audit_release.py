"""Check a local Planeptune ZIP without running or extracting its contents."""
import argparse
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import release_notices as rn
import portable_unity as unity
import runtime_audit


def require(ok, name):
    if not ok:
        raise ValueError(name)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def members(z, prefix=""):
    names = set()
    seen = set()
    for entry in z.infolist():
        path = entry.filename
        rel = path.removeprefix(prefix)
        require(path.startswith(prefix) and rel and not entry.is_dir() and "\\" not in rel and
                ":" not in rel and not rel.startswith("/") and not {"", ".", ".."}.intersection(rel.split("/"))
                and rel.casefold() not in seen, path)
        seen.add(rel.casefold())
        names.add(rel)
    return names


def index(z, prefix):
    names = members(z, prefix)
    sums = {}
    for line in z.read(prefix+"SHA256SUMS.txt").decode("utf-8-sig").splitlines():
        value, name = line.split("  ",1)
        require(re.fullmatch("[0-9a-f]{64}",value) and name not in sums, name)
        sums[name] = value
    require(names == set(sums)|{"SHA256SUMS.txt"} and "SHA256SUMS.txt" not in sums, "Incomplete index")
    for name,value in sums.items():
        with z.open(prefix+name) as stream:
            require(hashlib.file_digest(stream,"sha256").hexdigest() == value, name)
    return sums


def is_resource(path):
    name = path.casefold()
    return name.startswith("animationplayer/") or name.endswith((
        ".bundle",".assets",".resource",".ress",".unity3d",".hlsl.txt",
        ".png",".jpg",".jpeg",".webp",".dds",".tga",".bmp",".gif",
        ".wav",".ogg",".mp3",".usm",".hca",".mp4",".awb",".acb",
        ".fbx",".glb",".gltf",".obj",".pac",".cpk",".tid"))


def resource_comparison(actual, issues):
    # This is a technical comparison against a separately rebuilt baseline.
    # It never grants redistribution clearance or auto-accepts new binaries.
    ref = json.loads((HERE/"release_resources.json").read_bytes())
    expected = ref["files"]
    missing = sorted(expected.keys() - actual.keys())
    extra = sorted(actual.keys() - expected.keys())
    changed = sorted(k for k in expected.keys() & actual.keys() if actual[k]!=expected[k])
    if missing or extra or changed:
        issues.append("RESOURCE_BASELINE_DIFFERENCE")
    return dict(reference=ref["archive"], evidence_sha256=ref["evidence"],
                matches=len(expected)-len(missing)-len(changed), missing=missing,
                added=extra, changed=changed)


def packages(sums,read,issues,resources):
    rows = []
    ids = set()
    for path in sorted(k for k in sums if k.casefold().endswith(".svsmod")):
        with zipfile.ZipFile(io.BytesIO(read(path))) as mod:
            names = members(mod)
            if any(rn.media_binary(n) for n in names):
                issues.append("NESTED_MEDIA_REVIEW "+path)
            if any(unity.excluded(n) for n in names):
                issues.append("FMOD_DISTRIBUTION_REVIEW "+path)
            require(not mod.testzip(),path)
            payload = {n for n in names if n.startswith("payload/")}
            require(names == payload | {"manifest.json"}, "Unexpected package content: "+path)
            manifest = json.loads(mod.read("manifest.json"))
            require(manifest.get("game_build") == "11797782" and
                    all(type(manifest.get(k)) is int and manifest[k] == 1 for k in ("format", "sdk_api")),
                    "Incompatible SDK package: "+path)
            package_id = manifest["id"].casefold()
            require(package_id and package_id not in ids, "Duplicate or empty package ID: "+path)
            ids.add(package_id)
            require(len(payload) == len(manifest["files"]),path)
            for item in manifest["files"]:
                key = "payload/"+item["path"]
                require(key in payload, "Missing or duplicate package file: "+key)
                payload.remove(key)
                require(mod.getinfo(key).file_size == item["size"] and
                        sha(mod.read(key)) == item["sha256"],key)
                if is_resource(key):
                    resources[path+"!/"+key]=item["sha256"]
                if key.endswith("/svs-lua.exe"):
                    require(sha(mod.read(key)) == sums["svs-lua.exe"],"Different Lua worker")
            row = dict(path=path, id=manifest["id"], version=manifest["version"],
                       files=len(manifest["files"]), sha256=sums[path])
            if PurePosixPath(path).name != row["id"]+"-"+row["version"]+".svsmod":
                issues.append("PACKAGE_LABEL "+path+" → "+row["version"])
            rows.append(row)
    require({"local.svs.studio.lua","local.svs.graphics","local.svs.heroes","local.svs.extender"}
            <= {r["id"] for r in rows}, "Missing SDK runtime")
    return rows


def python_packages(sums, read, issues, staging):
    prefix = "EditorRuntime/Lib/site-packages/"
    sources = []
    if staging:
        sources.append(staging/prefix)
    sources.append(HERE/"gui/bin"/prefix)
    sources.append(HERE.parents[2]/"Мод SVS/build/unlimited-tools")
    variant = unity.NOTICE in sums
    transforms = {}
    if variant:
        unity.check_subset(sums)
        require(read(unity.NOTICE) == unity.DESCRIPTION.encode("utf8"), "UnityPy variant notice")
        for path in unity.ORIGINALS:
            source = sources[-1]/path
            rebuilt = unity.transform(path,source.read_bytes())
            require(rebuilt == read(prefix+path), "UnityPy variant "+path)
            transforms[path] = (unity.ORIGINALS[path],sha(rebuilt))
    def matches(src, file):
        rel = file.removeprefix(prefix)
        if variant and rel == unity.METADATA:
            return src == sources[-1]  # Verified against the explicit transformation above.
        return (src/rel).is_file() and digest(src/rel) == sums[file]
    rows = []
    for name in sorted(s for s in sums if s.startswith(prefix) and s.endswith(".dist-info/METADATA")):
        meta = BytesParser().parsebytes(read(name))
        folder = name.removesuffix("METADATA")
        docs = sorted(n for n in sums if n.startswith(folder) and
                      re.match("license|notice|copying|unlicense",PurePosixPath(n).name,re.I))
        required = meta.get_all("License-File",[])
        ident = meta["Name"]+" "+meta["Version"]
        if not docs or any(not any(n.endswith("/"+f) for n in docs) for f in required):
            issues.append("PYTHON_LICENSE "+ident)
        match = any(all(matches(src,file) for file in [name,*docs])
                    for src in sources)
        if not match:
            issues.append("PYTHON_REFERENCE "+ident)
        license_id = meta["License-Expression"] or meta["License"] or next(
            (v for v in meta.get_all("Classifier",[]) if v.startswith("License ::")), "")
        rows.append(dict(name=meta["Name"],version=meta["Version"],license_header=license_id.split("\n")[0].strip(),
                         metadata=name,reference_matches=match,documents={n:sums[n] for n in docs},
                         declared_files=required))
    require(len({r["name"].lower() for r in rows})==len(rows),"Duplicate Python distribution")
    marker = read("EditorRuntime/.planeptune-runtime").decode().splitlines()
    require(any("NumPy "+r["version"] in marker for r in rows if r["name"]=="numpy"),"NumPy mismatch")
    require("EditorRuntime/LICENSE.txt" in sums,"Python notice")
    return dict(unitypy_variant=unity.NOTICE if variant else None,marker=marker[:3],
                runtime=runtime_audit.compare(sums,read,issues),
                inventory=runtime_audit.check_distributions(sums,read,sources,issues,transforms),
                native=runtime_audit.check_binaries(sums,sources,issues),
                license=sums["EditorRuntime/LICENSE.txt"],distributions=rows)


def rust_packages(sums, read, issues):
    expected, files = rn.rust()
    bundled = json.loads(read("Notices/Rust.json"))
    catalog = {row["crate"]:row for row in bundled}
    require(len(bundled)==len(catalog),"Duplicate crate")
    missing = []
    for row in expected:
        key = row["crate"]
        actual = catalog.get(key)
        if actual is None:
            issues.append("RUST_MISSING "+key)
            missing.append(key)
            continue
        row["archive_documents"] = actual["documents"]
        row["matches"] = {}
        for file in set(row["documents"]) | set(actual["documents"]):
            n = "Notices/Rust/"+key+"/"+file
            row["matches"][file] = n in sums and n in files and sums[n] == sha(files[n])
        if row["windows"] and not actual["documents"]:
            issues.append("RUST_WINDOWS_NO_DOCUMENT "+key)
        if not all(row["matches"].values()):
            issues.append("RUST_NOTICE "+key)
        for field in ("checksum","license","windows","runtime","revision","license_from"):
            if field in actual and actual[field] != row.get(field):
                issues.append("RUST_METADATA "+key+" "+field)
    extra = sorted(set(catalog)-{r["crate"] for r in expected})
    for key in extra:
        issues.append("RUST_EXTRA "+key)
    listed = {"Notices/Rust/"+k+"/"+doc for k,row in catalog.items() for doc in row["documents"]}
    require(listed == {k for k in sums if k.startswith("Notices/Rust/")},"Rust notice inventory mismatch")
    for n,content in files.items():
        if not n.startswith("Notices/Rust/") and sums.get(n) != sha(content):
            issues.append("RUNTIME_NOTICE "+n)
    rev = files["Notices/Toolchain/git-commit-hash"].decode().strip()
    markers = {}
    for exe in ("svs-mod-manager.exe","svs-lua.exe"):
        raw = read(exe)
        markers[exe] = sorted({s.decode() for s in re.findall(rb"rustc/([a-f0-9]{40})",raw)})
        if rev not in markers[exe]:
            issues.append("RUST_COMPILER "+exe)
    return dict(target=rn.TARGET,compiler=files["Notices/Toolchain/version"].decode().strip(),
                markers=markers,lock_sha256={k:digest(HERE/k) for k in ("Cargo.lock","lua/Cargo.lock")},
                archive_count=len(catalog),windows_count=sum(bool(r["windows"]) for r in expected),
                documents_compared=sum(sum(r.get("matches",{}).values()) for r in expected),
                extra=extra, missing=missing, crates=expected)


def media(sums,read,issues):
    prefix = "EditorRuntime/Media/"
    found={k for k in sums if k.casefold().startswith(prefix.casefold())}
    marker=prefix+"External.json"
    if marker in sums:
        require(found=={marker} and read(marker)==rn.EXTERNAL_MEDIA,"Invalid Core media declaration")
        require(not any(rn.media_binary(name) for name in sums),"Unexpected media binary in Core")
        for lang in (("ru","en") if "Quickstart.ru.md" in sums else ("en",)):
            guide=read("Quickstart."+lang+".md")
            require(all(word in guide for word in (b"Core",b"ffmpeg.exe",b"ffprobe.exe")),"Media guide "+lang)
        return dict(mode="external",tools=["ffmpeg.exe","ffprobe.exe"],bundled=False)
    paths = rn.media()
    require(found=={prefix+k for k in paths},"Incomplete or unexpected media directory")
    matched = {k:digest(path)==sums.get(prefix+k) for k,path in paths.items()}
    text = read(prefix+"README.txt").decode("utf-8-sig")
    record = dict(mode="bundled",bundled=True,reference_matches=matched, details={})
    for field in ("Version","License","Source Code"):
        record[field] = re.search("^"+field+r": (.+)$",text,re.M)[1].strip()
    if not all(matched.values()):
        issues.append("MEDIA_REFERENCE")
        return record
    # Only use the installed media tools on PATH, after matching both binaries to the ZIP.
    for name in ("ffmpeg.exe","ffprobe.exe"):
        def capture(arg):
            return subprocess.check_output([paths[name],"-hide_banner",arg],timeout=15,
                                           stderr=subprocess.STDOUT,encoding="utf-8").strip()
        version,flags,license_text = capture("-version"),capture("-buildconf"),capture("-L")
        require(record["Version"]==version.split()[2],name+" version")
        require("--enable-gpl" in flags and "--enable-version3" in flags and "--enable-static" in flags and
                "--enable-nonfree" not in flags and "version 3" in license_text and
                "GPL v3" in record["License"] and b"Version 3, 29 June 2007" in read(prefix+"LICENSE"), name+" license")
        record["details"][name]=dict(version=version,configuration=flags,license=license_text,
                                     sha256=sums[prefix+name])
    issues.append("MEDIA_CORRESPONDING_SOURCE_REVIEW")
    return record


def audit(file,staging=None):
    value = digest(file)
    checksum, filename = Path(str(file)+".sha256").read_text("utf-8-sig").strip().split("  ",1)
    require(filename==file.name and checksum.lower()==value,"Archive SHA-256")
    report = dict(archive=file.name,sha256=value,bytes=file.stat().st_size,issues=[])
    issues = report["issues"]
    prefix = "Planeptune Studio/"
    with zipfile.ZipFile(file) as z:
        def read(name):return z.read(prefix+name)
        sums = index(z,prefix)
        resources = {name:value for name,value in sums.items() if is_resource(name)}
        report.update(indexed=len(sums),files=sums,packages=packages(sums,read,issues,resources),
                      python=python_packages(sums,read,issues,staging),
                      rust=rust_packages(sums,read,issues),media=media(sums,read,issues))
        report["resources"] = resource_comparison(resources,issues)
        versions = {}
        for n in sums:
            if n.lower().endswith((".exe",".dll",".pyd")):
                raw = read(n)
                if n=="Planeptune Studio.exe" and (b"Menu.Hero." in raw or b"Menu.Stat." in raw):
                    issues.append("EMBEDDED_GAME_MENU")
                # Record only explicit version strings from PE version resources, never load the module.
                v = re.search(rb"F\x00i\x00l\x00e\x00V\x00e\x00r\x00s\x00i\x00o\x00n\x00(?:\x00\x00){1,2}((?:[\x20-\x7e]\x00){1,100})",raw)
                versions[n] = v[1].decode("utf-16-le") if v else None
        report["binary_versions"] = versions
        require("Python "+str(versions.get("EditorRuntime/python312.dll")) in report["python"]["marker"],
                "Python interpreter mismatch")
        if "SDK/Lua/Guide.json" in sums:
            guide_version = json.loads(read("SDK/Lua/Guide.json"))["version"]
            require("SDK/Runtime/local.svs.studio.lua-"+guide_version+".svsmod" in sums, "Lua runtime/guide mismatch")
            report["lua_sdk"]=guide_version
        if any(unity.excluded(n) for n in sums):
            issues.append("FMOD_DISTRIBUTION_REVIEW")
        issues.extend(["UNITY_MONO_REVIEW","NATIVE_LIBRARIES_REVIEW","GAME_RESOURCES_REVIEW"])
        if staging:
            for n in ("svs-mod-manager.exe","svs-lua.exe","Planeptune Studio.exe"):
                if digest(staging/n)!=sums[n]:
                    issues.append("STAGING_DIFFERENCE "+n)
    return report


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("--staging",type=Path)
    parser.add_argument("--strict",action="store_true",help="Return 1 if any review item remains")
    args=parser.parse_args()
    result=audit(args.archive,args.staging)
    args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True),"utf8")
    print(result["sha256"],result["indexed"],len(result["python"]["distributions"]),
          result["rust"]["documents_compared"],result["issues"])
    if args.strict and result["issues"]:
        raise SystemExit(1)
