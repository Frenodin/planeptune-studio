"""Neptunia Riders VS Dogoos PC. Resolve primary addresses to UnityFS GUIDs."""
from game_maker import GameMaker, check

TITLE = "NeptuniaRidersVSDogoos"
HIGH = "Assets/AppData/Resource/Quality/HIGH/"
DATABASE = HIGH+"Database/Data/Object/DbCharaPlayer.asset"
ITEMS = HIGH+"Database/Data/Object/DbItem.asset"


def normal(players, addresses):
    row, = [r for r in players if r["id_"]==1]
    check((row["base_model_num_"],row["base_color_num_"],row["base_icon_key_name_"],
           row["equip_costume_"],row["map_icon_key_name_"])==(101,1,"C0101_001",300101,"icon_map_Neptune"),
          "Riders · Neptune")
    # 1510 is shared by the six players. Require review if a new edition actually supplies it.
    check({r["trans_model_num_"] for r in players}=={1510} and
          not any("/chara/c1510/" in n.lower() or "/chara/c0110/" in n.lower() for n in addresses),
          "Riders · unexpected transformation data")
    return row,dict(modelId=101,textureSet=1,itemId=300101,
        portrait=HIGH+"Interface/Icon/Textures/CharaUpShot/IconUS_C0101_001.png",
        mesh=HIGH+"Model/Chara/C0101/Prefab/C0101_001.prefab")


class Riders(GameMaker):
    game = 7
    title = app = TITLE
    guid_keys = True

    def identify(self):
        self.path(TITLE+".exe")
        with self.path(self.aa/"StandaloneWindows64/database_dbcharaplayer__qual_high_assets_all.bundle").open("rb") as f:
            header = f.read(64)
        check(header.startswith(b"UnityFS\0"),"Riders · DbCharaPlayer")
        self.version = header[12:].split(b"\0")[1].decode("ascii")

    def read(self, address, kind):
        env = self.open(address)
        key = self.container_key(address)
        obj, = [r for n,r in env.container.items() if n==key and r.type.name==kind]
        return obj

    def profile(self, portraits=True):
        db = self.read(DATABASE,"MonoBehaviour")
        players = db.read_typetree()["datas_"]
        row,spec = normal(players,self.ids)
        costumes = {str(r["id_"]):r["extend"]["unique_name_"] for r in
                    self.read(ITEMS,"MonoBehaviour").read_typetree()["datas_"] if 300101<=r["id_"]<=300104}
        check(str(spec["itemId"]) in costumes,"Riders · outfit")
        for field in ("mesh","portrait"):
            idx = self.ids[spec[field]]
            spec[field+"Id"] = idx
            spec[field+"Guid"] = self.internal[idx]
            spec[field+"Dependencies"] = list(self.links[idx])
        pictures = {}
        if portraits:
            image = self.read(spec["portrait"],"Texture2D")
            pic = image.read().image.convert("RGBA")
            pixels = pic.getchannel("A").getbbox()
            check(pixels,"portrait")
            pictures["normal"] = pic.crop(pixels)
            spec["portraitPathId"] = image.path_id
        profile = dict(format=1,app=self.app,game=self.game,version=self.version,playerId=row["id_"],
                       player=row["extend"]["unique_name_"],nameId=row["name_id_"],database=DATABASE,
                       databasePathId=db.path_id,catalogSha256=self.digest,forms={"normal":spec},
                       costumes=costumes,transModelByPlayer={str(r["id_"]):r["trans_model_num_"] for r in players},
                       prefabs=sorted(n for n in self.names if "/Model/Chara/C01" in n and n.endswith(".prefab")))
        return profile,pictures


if __name__=="__main__":
    import sys
    for row in Riders(sys.argv[1]).index():
        print(*row,sep="\t")

