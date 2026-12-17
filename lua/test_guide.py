"""Regression checks with a real worker and a disposable copy of the SDK."""
from pathlib import Path
import shutil
import sys
import tempfile

from generate_guide import generate, ROOT


def main(worker):
    def expect(error):
        try:
            generate(worker, sdk, guide, True)
        except ValueError as exc:
            if error not in str(exc):
                raise
            print("PASS rejected", exc)
        else:
            raise AssertionError(error)

    with tempfile.TemporaryDirectory() as temp:
        sdk = Path(temp) / "SDK"
        shutil.copytree(ROOT / "SDK", sdk)
        guide = Path(temp) / "guide.txt"
        original = (ROOT / "guide.txt").read_text("utf-8")
        guide.write_text(original, "utf-8")
        generate(worker, sdk, guide, True)
        file = sdk / "fixture.lua"
        file.write_text('svs.on("timer", function(e)\n  svs.hero.removed(1)\nend)', "utf-8")
        expect("fixture.lua:2 missing method svs.hero.removed")
        file.write_text('svs.on("timer.removed", function() end)', "utf-8")
        expect("missing event timer.removed")
        file.unlink()
        guide.write_text(original.replace("hero.heal|", "hero.removed|"), "utf-8")
        expect("missing API svs.hero.removed")
        guide.write_text(original.replace("hero.heal|hero,amount", "hero.heal|hero"), "utf-8")
        expect("wrong arity for svs.hero.heal")
        guide.write_text(original, "utf-8")
        for filename in ("Reference.ru.md", "Reference.en.md", "API.json", "Guide.json"):
            file = sdk / filename
            file.write_text("obsolete", "utf-8")
            expect("Stale " + filename)
            shutil.copyfile(ROOT / "SDK" / filename, file)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
