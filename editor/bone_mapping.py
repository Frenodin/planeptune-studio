"""Report the exact pre-bind skeleton selected in the import browser."""
import json
from pathlib import Path
import sys
from rebirth_build import open_donor,prepare


def inspect(folder,cli,game,person,slot,costume,accessory,weapon):
    tools=Path(cli).parent
    source=open_donor(dict(game=int(game),folder=Path(folder)),tools)
    opts=dict(slot=slot,costume=int(costume),accessory=int(accessory),weapon=int(weapon),pose=0)
    return prepare(source,None,None,person,opts,tools,inspect_rig=True)


if __name__=="__main__":
    print(json.dumps(inspect(*sys.argv[1:])))
