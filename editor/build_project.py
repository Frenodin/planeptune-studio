"""Build a saved Studio project, verify the result and publish only a complete folder."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from editor_text import tr


def verify_output(folder, sources, report, tools, problem):
    import workspace as ws
    from editor import cli
    manifest = folder / "project-output.json"
    data = json.loads(manifest.read_bytes())
    if (data["format"] != 1 or data["build"] != ws.BUILD or data["sources"] != sources
            or not data["files"]):
        raise ValueError(manifest.name)
    packages = []
    checked = set()
    for entry in data["files"]:
        path = (folder / entry["path"]).resolve()
        if (not path.is_relative_to(folder) or path in checked or not entry["documents"]
                or not set(entry["documents"]).issubset(sources)
                or ws.current(path) != entry["sha256"]):
            problem([k for k in entry["documents"] if k in sources], "SHA-256 · " + str(entry["path"]))
            return
        checked.add(path)
        if path.suffix.lower() == ".svsmod":
            packages.append(path)
    if {p for p in folder.rglob("*") if p.is_file()} != checked | {manifest}:
        raise ValueError("project-output.json · " + tr("Состав сборки изменился", "Unexpected build contents"))
    if packages:
        try:
            cli(tools, "verify", *packages)
        except ValueError as exc:
            owners = {key for f in data["files"] if Path(f["path"]).name in str(exc) for key in f["documents"]}
            problem(sorted(owners), str(exc))
            return
    report.update(packages=len(packages), files=data["files"], sources=sources,
                  manifest_sha256=ws.current(manifest))


def build(project, game, dest, report):
    import workspace as ws
    from stand import MOD, PORTABLE
    from project_review import review
    tools = MOD if PORTABLE else Path(__file__).resolve().parents[1] / "gui/bin"
    name = project / ws.FILE
    def problem(keys, message, error=None):
        for key in keys or [ws.FILE]:
            issue = dict(path=str(project / key), message=message)
            if isinstance(error, json.JSONDecodeError):
                issue.update(line=error.lineno, column=error.colno)
            report["errors"].append(issue)

    report["stage"] = "project"
    if not name.is_file():
        raise FileNotFoundError(name)
    if not (game / "GameAssembly.dll").is_file():
        raise FileNotFoundError(game / "GameAssembly.dll")
    with ws.lock(project, recover_pending=False):
        before = ws.current(name)
        doc = ws.contents(project)
        report.update(id=doc["id"], name=doc["name"])
        sources = {k:ws.current(path) for k,path in ws.documents(project)}
        for key in sorted(doc["files"].keys() - sources.keys()):
            problem([key], tr("Отсутствует сохранённый документ", "Missing saved document"))
        if report["errors"]:
            return 1
        report["stage"] = "export"
        with tempfile.TemporaryDirectory(prefix=".staging-", dir=dest) as tmp:
            os.environ["SVS_EDITOR_EXPORTS"] = tmp
            result = review(game, tools, project, {"cmd":"export-project"}, on_error=problem)
            report["checks"] = [s for s in result["lines"] if not result["output"] or result["output"] not in s]
            if result["errors"] or not result["output"]:
                if not report["errors"]:
                    problem([], "\n".join(s for s in result["lines"] if s.startswith("×")))
                return 1
            report["stage"] = "verify"
            folder = Path(result["output"]).resolve()
            if folder.parent != Path(tmp).resolve():
                raise ValueError(str(folder))
            verify_output(folder, sources, report, tools, problem)
            if report["errors"]:
                return 1
            if ws.current(name) != before:
                raise ValueError(tr("Описание проекта изменилось", "Project manifest changed"))
            for key, path in ws.documents(project):
                if sources.get(key) != ws.current(path):
                    problem([key], tr("Документ изменился", "Changed document"))
            for key in sources:
                if not (project/key).is_file():
                    problem([key], tr("Документ исчез", "Missing document"))
            if report["errors"]:
                return 1
            report["stage"] = "publish"
            folder.rename(dest / "Build")
    report.update(stage="complete")
    return 0


def run(project, game, dest, report, clock):
    # A consumer watching Run-* must never see a partial folder or a build without its report.
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".prepare-", dir=dest.parent) as temp:
        work = Path(temp) / "run"
        work.mkdir()
        try:
            code = build(project, game, work, report)
        except Exception as exc:
            code = 2 if isinstance(exc, OSError) or report["stage"] == "publish" else 1
            error = dict(path=str(getattr(exc, "filename", None) or report["project"]),
                         message=str(exc) or type(exc).__name__)
            if isinstance(exc, json.JSONDecodeError):
                error.update(line=exc.lineno, column=exc.colno)
            report["errors"].append(error)
        report.update(exit_code=code, elapsed_ms=round((time.monotonic()-clock)*1000))
        if code == 0:
            report["output"] = str(dest / "Build")
        else:
            work = Path(temp) / "failure"
            work.mkdir()
        with (work / "report.json").open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
        work.rename(dest)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="Project.svsstudio.json or project folder")
    parser.add_argument("--game", required=True, type=Path, help="PC game folder")
    parser.add_argument("--output", required=True, type=Path, help="Parent for a new run folder")
    parser.add_argument("--lang", choices=["ru","en"], default="ru")
    args = parser.parse_args()
    project = args.project.resolve()
    if project.is_file() or project.name.lower() == "project.svsstudio.json":
        if project.name.lower() != "project.svsstudio.json":
            parser.error("Expected Project.svsstudio.json or project folder")
        project = project.parent
    game, parent = args.game.resolve(), args.output.resolve()
    os.environ["SVS_EDITOR_LANG"] = args.lang
    os.environ.pop("SVS_STUDIO_ACTIVE", None)
    os.environ["SVS_STUDIO_ROOT"] = str(project.parent.parent)
    os.environ["SVS_EDITOR_PROJECTS"] = str(project)
    import workspace as ws
    started = datetime.now(timezone.utc)
    clock = time.monotonic()
    report = dict(format=1, build=ws.BUILD, project=str(project / ws.FILE), stage="setup",
                  started=started.isoformat(), output=None, errors=[], checks=[])
    dest = parent / (started.strftime("Run-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    path = None
    try:
        if parent.is_relative_to(game) or parent.is_relative_to(project):
            raise ValueError(tr("Выберите папку вне игры и проекта", "Choose an output outside game and project"))
        code = run(project, game, dest, report, clock)
        path = dest / "report.json"
    except Exception as exc:
        code = 2
        report["output"] = None
        report["errors"].append(dict(path=str(getattr(exc, "filename", None) or parent),
                                     message=str(exc) or type(exc).__name__))
    print(json.dumps(dict(exit_code=code, report=str(path) if path else None, output=report["output"],
                          errors=report["errors"]), ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
