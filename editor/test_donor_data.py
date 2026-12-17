import unittest
from struct import pack_into
from donor_data import commands, decode
from rebirth_motion import collection


class DataPreviewTests(unittest.TestCase):
    def test_command_bounds(self):
        for order, tag in (("<", b"L"), (">", b"B")):
            buf = bytearray(104)
            buf[:6] = b"STCM2"+tag
            pack_into(order+"2I", buf, 32, len(buf), 0)
            buf[64:76] = b"CODE_START_\0"
            pack_into(order+"4I", buf, 76, 0, 1551, 0, 16)
            buf[92:] = b"EXPORT_DATA\0"
            row, = commands(bytes(buf))
            self.assertEqual((row["key"], row["offset"]), ("1551", 76))
            for bad in (0, 15, 17, 0xffffffff):
                pack_into(order+"I", buf, 88, bad)
                with self.assertRaises(ValueError):
                    list(commands(bytes(buf)))

    def test_cl3_duplicate_assets(self):
        buf = bytearray(256+560*3+4)
        pack_into("<4s4I",buf,0,b"CL3L",0,3,2,64)
        buf[64:79] = b"FILE_COLLECTION"
        pack_into("<3I",buf,96,3,len(buf)-256,256)
        for i,k in enumerate([b"main.DAT", b"test.tid", b"test.tid"]):
            pack_into("<8s",buf,256+i*560,k)
            pack_into("<II",buf,256+i*560+516,1680,4)
        self.assertEqual(list(collection(buf,"<","main.DAT")),["main.DAT"])
        with self.assertRaises(ValueError):
            collection(buf,"<")
        buf[816:824] = b"MAIN.dat"
        with self.assertRaises(ValueError):
            collection(buf,"<","main.DAT")

    def test_cell_overview(self):
        from donor_world import overview
        sky = ("model10",{},{"m02_sky":"sky.tid"})
        land = ("model00",{},{"rock":"rock.tid"})
        mixed = ("main",{},{"ground":"grass.tid","sky":"sky.tid"})
        original = [sky,land,mixed]
        self.assertEqual(overview(original),[land,mixed])
        self.assertEqual(overview([sky]),[sky])
        self.assertEqual(len(original),3)

    def test_vii_numbered_entry(self):
        buf = bytearray(256+560+104)
        pack_into("<4s4I",buf,0,b"CL3L",0,3,2,64)
        buf[64:79] = b"FILE_COLLECTION"
        pack_into("<3I",buf,96,1,len(buf)-256,256)
        pack_into("<512s",buf,256,b"52701_main.DAT")
        pack_into("<II",buf,256+516,560,104)
        buf[816:822] = b"STCM2L"
        pack_into("<2I",buf,816+32,104,0)
        buf[880:892] = b"CODE_START_\0"
        pack_into("<4I",buf,892,0,1551,0,16)
        buf[908:] = b"EXPORT_DATA\0"
        row, = decode(bytes(buf),"skill/52701/main.cl3",4)
        self.assertEqual(row["key"],"1551")
        for game,path in ((4,"skill/52702/main.cl3"),(2,"skill/52701/main.cl3")):
            with self.assertRaises(ValueError):
                list(decode(bytes(buf),path,game))
        pack_into("<512s",buf,256,b"99999_main.DAT")
        row, = decode(bytes(buf),"skill/65606/main.cl3",4)
        self.assertEqual(row["key"],"1551")
        with self.assertRaises(ValueError):
            list(decode(bytes(buf),"event/script/65606/main.cl3",4))

    def test_table(self):
        buf = bytearray(96)
        pack_into("<II",buf,0,42,0)
        pack_into("<4H",buf,8,0,0,5,4)
        buf[16:21] = b"Title"
        buf[32:36] = b"GBNL"
        pack_into("<7I",buf,52,0,1,8,2,8,1,16)
        row, = decode(bytes(buf),"test.gbin",2)
        self.assertEqual(row["text"],"Title")
        self.assertIn("T0   42",row["fields"])
        for off in (52,56,60,64,68,76):
            bad = bytearray(buf)
            pack_into("<I",bad,off,0xffffffff)
            with self.assertRaises(ValueError):
                list(decode(bytes(bad),"test.gbin",2))
