"""Synthetic archives, cues and media selectors. No game installation or codecs."""
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))

from donor_embedded_media import BASE,header_rows,token,variable_rows
from donor_media import adx_input,bank,transfer,xwb
from donor_movie import adx_packets,arguments,describe,extension,prepare,selected
from donor_sound_names import cues,inferred_roles,labels,sound_waves
from donor_streams import Entry,switch_end
from donor_switch_media import named
from sound_banks import names,table,waves


def utf(fields,missing=0,title="Header"):
    strings=title.encode()+b"\0"
    columns=row=binary=b""
    for key,value in fields.items():
        name=len(strings)
        strings+=key.encode()+b"\0"
        if isinstance(value,bytes):
            kind=11
            row+=struct.pack(">II",len(binary),len(value))
            binary+=value
        elif isinstance(value,str):
            kind=10
            row+=struct.pack(">I",len(strings))
            strings+=value.encode()+b"\0"
        else:
            kind=4
            row+=struct.pack(">I",value)
        columns+=struct.pack(">BI",0x50+kind,name)
    pos=24+len(columns)
    text=pos+len(row)
    data=text+len(strings)
    return struct.pack(">4s5IHHI",b"@UTF",data+len(binary),pos,text,data,0,
                       len(fields),len(row)-missing,1)+columns+row+strings+binary


def sheet():
    return dict(WaveformTable=utf(dict(MemoryAwbId=7,StreamAwbId=11)),
                CueNameTable=utf(dict(CueIndex=0,CueName="bell")),
                CueTable=utf(dict(ReferenceType=3,ReferenceIndex=0)),
                SequenceTable=utf(dict(TrackIndex=b"\0\0")),
                TrackTable=utf(dict(EventIndex=0)),
                CommandTable=utf(dict(Command=struct.pack(">HBHH",2003,4,1,0))))


def xsb():
    data=bytearray(232)
    struct.pack_into("<4sHH",data,0,b"SDBK",46,43)
    struct.pack_into("<HHHHBH11I",data,19,1,0,0,1,1,1,5,214,0xffffffff,227,0,0,0,138,0,220,202)
    data[138:142]=b"WIND"
    struct.pack_into("<HHB",data,209,12,17,0)
    struct.pack_into("<BI",data,214,4,202)
    struct.pack_into("<I",data,220,227)
    data[227:]=b"Gust\0"
    return bytes(data)


def adx(ch=2,count=35):
    head=struct.pack(">HH4BII",0x8000,36,3,18,4,ch,20000,count)
    return head.ljust(34,b"\0")+b"(c)CRI"+bytes(((count+31)//32)*18*ch)


def packet(kind,data):
    head=struct.pack(">4sIHHBxxB",b"@SFA",24+len(data),24,0,0,kind)
    return head.ljust(32,b"\0")+data


class CollectionTests(unittest.TestCase):
    def test_pac_atrac9_keeps_jingle_id_and_checks_wave_guid(self):
        from donor_embedded_media import pac_entries
        from donor_media import original
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"Steam_appid.txt").write_text("353270", "ascii")
            r = SimpleNamespace(archive="DLC/One.pac", name="jingle/00004.at9", index=122, size=64, offset=123)
            raw = bytearray(64)
            raw[:4],raw[8:16],raw[20:22] = b"RIFF",b"WAVEfmt ",b"\xfe\xff"
            raw[44:60] = bytes.fromhex("d242e147ba368d4d88fc61654f8c836c")
            with patch("rebirth.Install") as install, patch("donor_media.export") as export:
                s = install.return_value
                s.game, s.entries = 3, {r.name:[r]}
                s.choose.return_value = r
                s.read.return_value = raw
                asset, = pac_entries(s)
                self.assertEqual(asset.record(), [r.archive, 122, 64, r.name, "music"])
                original(root, root, 3, r.archive, r.name, 122, root, -1)
                self.assertEqual(export.call_args[0][0], raw)
                raw[45] = 0
                with self.assertRaisesRegex(ValueError, "ATRAC9"):
                    original(root, root, 3, r.archive, r.name, 122, root, -1)

    def test_member_identity_and_bounds(self):
        for parent,member in ((-1,0),(65536,0),(0,1024),(0,-1)):
            with self.assertRaises(ValueError):
                token(parent,member)
        self.assertEqual(token(12,1023)+1,token(13,0))
        self.assertEqual(token(0,0),BASE)

    def test_index_only_cl3_and_member_extent(self):
        for order,tag in (("<",b"CL3L"),(">",b"CL3B")):
            data=bytearray(704)
            data[:4]=tag
            data[64:80]=b"FILE_COLLECTION\0"
            struct.pack_into(order+"III",data,96,1,568,144)
            data[144:152]=b"wind.acb"
            struct.pack_into(order+"II",data,144+516,560,8)
            row,=header_rows("game","parts.cl3",5,data,712)
            self.assertEqual((row.name,row.offset,row.index,row.size),
                             ("parts.cl3/000/wind.acb",704,token(5,0),8))
            struct.pack_into(order+"II",data,144+516,561,8)
            with self.assertRaises(ValueError):
                list(header_rows("game","parts.cl3",5,data,712))

    def test_global_ahx_only_typed_and_padded(self):
        from ahx_voice import SYNC,END
        data=b"STCM2B".ljust(32,b"\0")+b"\x80\0\0 \x11\0\0\1"+bytes(22)+b"(c)CRI"+SYNC+END+b"\0\0"
        script=SimpleNamespace(global_ranges=lambda:[(16,len(data),False),(16,len(data),True)],
                               symbol=lambda p:"SE_WIND")
        with patch("donor_stcm.Script",return_value=script):
            row,=variable_rows("se","map.dat",2,data,[(0,len(data))])
            self.assertEqual(row.name,"map.dat/000/SE_WIND.ahx")
            self.assertEqual(row.offset+row.size,len(data)-2)
            with self.assertRaises(ValueError):
                list(variable_rows("se","map.dat",2,data[:-1]+b"x",[(0,len(data))]))

    def test_switch_ranges_and_name(self):
        obj=SimpleNamespace(keys=[0,32,104857632],blocks=[(0,32,True),(32,104857600,False)])
        self.assertEqual(switch_end(obj,16),32)
        self.assertEqual(switch_end(obj,32),32)
        self.assertEqual(switch_end(obj,95000000),95000000)
        data=struct.pack("<I",8)+b"wind.acb"+struct.pack("<I",4)+b"@UTF"
        self.assertEqual(named(data),("wind.acb",b"@UTF"))
        with self.assertRaises(ValueError):
            named(data.replace(b"wind",b"../a"))
        with self.assertRaises(ValueError):
            named(data[:-1])

    def test_effect_paths_are_not_dialogue(self):
        for arc,name,expected in (("se","event/a.ahx","audio"),("pack","event/effect/m.acb","audio"),
                ("game","battle/parts/s.acb","audio"),("game","voice/event/b.hca","voice"),
                ("audio","bgm/01.hca","music"),("movie","event/ed.usm","video")):
            self.assertEqual(Entry(arc,name,8,7,None).record(),[arc,8,7,name,expected])


class SoundTableTests(unittest.TestCase):
    def test_inferred_roles_need_cue_shape_and_wave_properties(self):
        banks=("data/SOUND.xwb","data/SOUND_E.xwb","data/SOUND_S.xwb","data/Other.xwb")
        rows=[]
        titles={}
        expected={}
        for i,(bank,seconds,channels,title,role) in enumerate((
                (0,84,2,"001","music"),(0,30,2,"037","music"),
                (0,1.3,1,"101",None),(0,14,2,"103",None),
                (0,64,2,"02003",None),(0,121,2,"",None),
                (0,1.9,1,"00010101","voice"),(0,2.1,1,"0002001","voice"),
                (1,1.6,1,"00010102be 1","voice"),(1,1.8,1,"0000001_a","voice"),
                (0,2.7,1,"00010102 · 00010109",None),(0,4,2,"00010102",None),
                (1,90,2,"001",None),(2,1.6,1,"00010101",None),(3,50,2,"010",None))):
            arc=banks[bank]
            key=arc+"#"+str(i)
            rows.append([arc,i,2048,seconds,channels,48000])
            if title:titles[key]=title
            if role:expected[key]=role
        copy=dict(titles)
        for g in (1,2,3):self.assertEqual(inferred_roles(g,rows,titles),expected)
        for g in (4,5,12,21):self.assertEqual(inferred_roles(g,rows,titles),{})
        self.assertEqual(titles,copy)

    def test_effect_paths_do_not_promote_character_names_to_voice(self):
        for archive,name,expected in (
                ("data/GAME00000.pac","model/chara/001/sound/001.acb","audio"),
                ("DLC/dlc.pac","model/chara2/007/sound/0800.acb","audio"),
                ("game.pac","event/script/015/main.cl3/004/CueSheet_0.acb","audio"),
                ("game.pac","model/map/0900/main.cl3/013/bird_voice.acb","audio"),
                ("masterWin64/GxArchivedFile001.dat","12.CL3/005/OverFlowChara.acb","audio"),
                ("masterWin64/GxArchivedFile052.dat","052/CL3/00014/004/ZNP_sy_Character_Change.acb","audio"),
                ("data/GAME00000.pac","voice/battle/0001.hca","voice"),
                ("VOICE.xwb","VOICE #0","voice"),
                ("archive","model/chara/001/sound/001.acb","voice")):
            self.assertEqual(Entry(archive,name,5,8,None).record(),[archive,5,8,name,expected])

    def test_header_stride_repair_limited_to_known_versions(self):
        for cols,missing in ((64,8),(96,24)):
            fields={f"f{i}":i for i in range(cols)}
            self.assertEqual(table(utf(fields,missing)),[fields])
            with self.assertRaises(ValueError):
                table(utf(fields,missing,title="CueTable"))
            with self.assertRaises(ValueError):
                table(utf(fields,missing-1))

    def test_legacy_command_table_and_streaming_ids(self):
        data=sheet()
        self.assertEqual(names(data),{7:["bell"]})
        self.assertEqual(names(data,streaming=True),{11:["bell"]})
        data["TrackEventTable"]=data.pop("CommandTable")
        self.assertEqual(names(data),{7:["bell"]})

    def test_awb_payload_and_damaged_table(self):
        head=b"AFS2"+bytes((1,2,2,0))+struct.pack("<IHHH",1,1,0,7)
        data=sheet()
        for start,end in ((22,26),(18,26),(22,28)):
            data["AwbFile"]=head+struct.pack("<HH",start,end)+b"wave"
            if start==22 and end==26:
                self.assertEqual(waves(utf(data)),{7:("bell",b"wave")})
            else:
                with self.assertRaises(ValueError):
                    waves(utf(data))

    def test_xact_simple_and_wrapped(self):
        bank=xsb()
        for data in (bank,struct.pack("<4I",16,len(bank),0,0)+bank):
            self.assertEqual(list(cues(data)),[("wind",17,"Gust")])
        with self.assertRaises(ValueError):
            list(cues(bank[:-1]))

    def test_wsb_embedded_wave_and_standalone_cue_sheet(self):
        sheet=xsb()
        offset=(16+len(sheet)+15)&~15
        wave=bytearray(176)
        struct.pack_into("<4s4I",wave,0,b"WBND",46,44,52,96)
        struct.pack_into("<10I",wave,20,148,24,172,0,0,0,172,4,0x80000,1)
        struct.pack_into("<I",wave,124,24)
        fmt=(1<<31)|(2<<23)|(48000<<5)|(1<<2)
        struct.pack_into("<6I",wave,148,2<<4,fmt,0,4,0,0)
        wave[172:]=b"\1\0\2\0"
        def pack(pos,n):
            return (struct.pack("<4I",16,len(sheet),pos,n)+sheet).ljust(offset,b"\0")
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"Wind.wsb"
            path.write_bytes(pack(0,0))
            self.assertEqual(list(bank(path)),[])
            path.write_bytes(pack(offset,len(wave))+wave)
            entry,=bank(path)
            self.assertEqual(entry[2:4],(offset+172,4))
            self.assertTrue(xwb(path,0).endswith(wave[172:]))
            self.assertEqual(labels(Path(d).resolve(),[["Wind.wsb",17]]),{"Wind.wsb#17":"Gust"})
            for broken in (pack(offset-1,len(wave))+wave,pack(offset,len(wave)-1)+wave,
                           pack(offset,len(wave))+wave[:-1]):
                path.write_bytes(broken)
                with self.assertRaises(ValueError):
                    list(bank(path))

    def test_weighted_xact_event(self):
        data=bytearray(51)
        data[0]=1
        struct.pack_into("<HB",data,7,51,1)
        struct.pack_into("<I",data,11,19)
        data[19:21]=b"\1\3"
        struct.pack_into("<H",data,33,2)
        struct.pack_into("<HBBB",data,41,23,2,0,40)
        struct.pack_into("<HBBB",data,46,99,3,41,100)
        self.assertEqual(list(sound_waves(data,0,len(data))),[(23,2),(99,3)])
        data[33]=4
        with self.assertRaises(ValueError):
            list(sound_waves(data,0,len(data)))

    def test_labels_use_archive_and_track_not_row_position(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/"audio").mkdir()
            (root/"audio"/"fx.xsb").write_bytes(xsb())
            (root/"audio"/"unreadable.xsb").write_bytes(b"unknown")
            (root/"audio"/"voice.acb").write_bytes(utf(sheet()))
            self.assertEqual(labels(root,[["audio/Wind.xwb",4],["audio/Wind.xwb",17],
                                          ["audio/voice.awb",11],["audio/voice.awb",7]]),
                             {"audio/Wind.xwb#17":"Gust","audio/voice.awb#11":"bell"})


class SoundtrackTests(unittest.TestCase):
    def test_adx_end_record_requires_whole_blocks(self):
        raw=adx()
        end=b"\x80\x01\x00\x0e"+bytes(14)
        self.assertEqual(adx_input(raw+end),(raw,["-af","atrim=end_sample=35"]))
        for damaged in (raw[:-1]+end,raw+end[:-1]+b"a",raw+end+end):
            self.assertEqual(adx_input(damaged),(damaged,[]))
        self.assertEqual(adx_input(adx(1,32)+end),(adx(1,32),[]))

    def test_usm_stream_without_codec_hint(self):
        info=utf(dict(num_channels=2,sampling_rate=20000,total_samples=35))
        data=packet(1,info)+packet(0,adx())
        self.assertEqual(list(adx_packets(io.BytesIO(data),len(data),0)),[adx()])
        complete=data+packet(0,b"\x80\x01\x00\x0e"+bytes(14))
        self.assertEqual(list(adx_packets(io.BytesIO(complete),len(complete),0)),[adx()])
        for damaged in (data[:-1],packet(0,adx()),packet(1,info)+packet(0,adx(1)),
                        data+packet(0,b"bad"),packet(1,info)+packet(0,adx()[:-1])):
            with self.assertRaises(ValueError):
                list(adx_packets(io.BytesIO(damaged),len(damaged),0))

    def test_probe_format_and_stream_ordinals(self):
        self.assertEqual(extension(b"KB2j"),".bk2")
        self.assertEqual(extension(b"\0\0\0\0ftyp"),".mp4")
        self.assertEqual(arguments(Path("test.pam"))[:4],["-protocol_whitelist","file","-f","mpeg"])
        with self.assertRaises(ValueError):
            arguments(Path("list.txt"))
        rows=[dict(codec_name="aac",index=3),dict(codec_name="wmapro",index=9)]
        self.assertEqual(list(describe(rows)["waves"]),["0","1"])
        self.assertEqual(selected(None,rows,1,None,None),([],["-map","0:a:1"]))
        self.assertEqual(selected(None,rows,-1,None,None),([],[]))
        with self.assertRaises(ValueError):
            selected(None,rows,2,None,None)

    def test_list_on_silent_video_and_selection_bounds(self):
        with patch("donor_movie.tracks",return_value=[]):
            self.assertEqual(prepare(None,None,None,-2),dict(video=True,waves={}))
            for index in (-4,0,65535,65536,65600):
                with self.assertRaises(ValueError):
                    prepare(None,None,None,index)

    def test_preserve_original_unless_a_movie_selector_is_supplied(self):
        response={"path":"original.usm"}
        with patch("donor_media.original",return_value=response),patch("donor_movie.prepare") as make:
            args=(Path("."),None,6,"archive","movie.usm",4,Path("out"))
            self.assertEqual(transfer(*args,-1),response)
            make.assert_not_called()
            for index in (-3,-2,0,1,65536,65537):
                transfer(*args,index)
                make.assert_called_with(Path("."),Path("original.usm"),Path("out"),index)


if __name__=="__main__":
    unittest.main()
