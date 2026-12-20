"""Small independent media headers. No game files or external decoders required."""
from pathlib import Path
from struct import pack,pack_into
import tempfile
from types import SimpleNamespace
import unittest
from uuid import UUID
from donor_legacy_media_data import _asf,_ogg,_usm,_xact,data_rows


def page(seq,flags,granule,packet):
    header=pack("<4sBBQIIIBB",b"OggS",0,flags,granule,73,seq,0,1,len(packet))
    return header+packet


class MediaTests(unittest.TestCase):
    def test_vorbis_pages_and_tags(self):
        head=b"\x01vorbis"+pack("<IBIiii",0,2,48000,0,128000,0)+b"\xb8\x01"
        tags=b"\x03vorbis"+pack("<I",4)+b"Test"+pack("<II",1,7)+b"TITLE=A"+b"\x01"
        data=page(0,2,0,head)+page(1,0,0,tags)+page(2,4,96000,b"abc")
        rows=list(_ogg(data,72))
        self.assertIn("2.000 s",rows[0]["text"])
        self.assertEqual(rows[1]["text"],"Test")
        self.assertEqual(rows[2]["text"],"TITLE=A")
        with self.assertRaises(ValueError):list(_ogg(data[:-1],0))

    def test_large_wave_banks_have_no_whole_file_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"test.wwb"
            b=bytearray(172)
            pack_into("<4s4I",b,0,b"WBND",46,44,52,96)
            pack_into("<10I",b,20,148,24,0,0,0,0,172,192000,0,1)
            pack_into("<I",b,124,24)
            pack_into("<6I",b,148,48000<<4,48000<<5|8,0,192000,0,0)
            with p.open("wb") as f:
                f.write(b)
                f.truncate(172+192000)
            src=SimpleNamespace(_structured_paths={})
            rows=list(_xact(src,p,p.name))
            self.assertEqual([r["kind"] for r in rows],["XACT","PCM"])
            self.assertIn("1.000 s",rows[1]["text"])
            self.assertEqual(rows[1]["offset"],172)

    def test_stream_headers_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"video"
            path.write_bytes(pack(">4sIHH",b"CRID",24,24,0)+bytes(20))
            self.assertEqual(list(_usm(path))[0]["text"],"CRID [0]")
            with self.assertRaises(ValueError):list(_asf(path))
            guid=UUID("75b22630-668e-11cf-a6d9-00aa0062ce6c").bytes_le
            prop=UUID("8cabdca1-a947-11cf-8ee4-00c00c205365").bytes_le
            path.write_bytes(guid+pack("<QIH",134,1,0)+prop+pack("<Q",104)+bytes(16)+
                             pack("<6Q4I",134,0,0,23000000,0,300,0,0,0,12000))
            self.assertIn("2.000 s",list(_asf(path))[0]["text"])

    def test_identity_before_file_access(self):
        src=SimpleNamespace(_structured_catalog=[(0,"clip","index",12,0,0)])
        with self.assertRaises(ValueError):data_rows(src,"index","other",0)


if __name__=="__main__":unittest.main()
