from io import BytesIO
import struct
import unittest
from threading import Event

import ahx_voice as ahx


def voice(rate=48000, samples=1500):
    header=struct.pack(">8sII4s10x6s",b"\x80\0\0\x20\x11\0\0\x01",rate,samples,b"\0\0\x06\0",b"(c)CRI")
    return header+ahx.SYNC+bytes(18)+ahx.SYNC+bytes(10)+ahx.END


class VoiceFrames(unittest.TestCase):
    def test_padding_and_clock(self):
        for rate in (48000,44100):
            buf=BytesIO()
            self.assertEqual(ahx.unpack(voice(rate),buf),(rate,1500))
            self.assertEqual(buf.getvalue(),(ahx.SYNC+bytes(1040))*2)

    def test_incomplete_or_invalid(self):
        data=voice()
        for bad in (b"",data[:-1],data[:40]+bytes(1050)+data[40:],
                    data[:19]+b"\x08"+data[20:],data[:36]+data[58:],
                    data.replace(ahx.SYNC,b"AAAA"),voice(rate=123),voice(samples=0),
                    voice(samples=3000),data[:-16]+data[36:]):
            with self.subTest(length=len(bad)),self.assertRaises(ValueError):
                ahx.unpack(bad,BytesIO())

    def test_cancellation(self):
        event=Event()
        event.set()
        with self.assertRaises(InterruptedError):ahx.unpack(voice(),BytesIO(),event)
