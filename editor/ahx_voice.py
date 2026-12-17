"""Read the unencrypted CRI AHX 0x11 voice streams on the 2010 disc."""
from pathlib import Path
import struct
import tempfile
import wave
from editor_text import tr

SYNC = b"\xff\xf5\xe0\xc0"
END = b"\x80\x01\x00\x0cAHXE(c)CRI\0\0"
FRAME = 1044
BLOCK = 1152
# On this disc the number of blocks is ceil((samples + 576) / 1152).
LEAD = BLOCK // 2
LIMIT = 128 << 20


def require(ok):
    if not ok:
        raise ValueError(tr("AHX · неподдерживаемый заголовок или повреждённый поток",
                            "AHX · unsupported header or damaged stream"))


def unpack(data, out, cancel=None):
    require(66 <= len(data) <= LIMIT and data[:8] == b"\x80\0\0\x20\x11\0\0\x01"
            and data[16:20] == b"\0\0\x06\0" and data[30:36] == b"(c)CRI" and data.endswith(END))
    rate, samples = struct.unpack_from(">II", data, 8)
    require(rate in (44100, 48000) and 0 < samples <= rate * 900)
    count = (samples + LEAD + BLOCK - 1) // BLOCK
    end, pos = len(data) - len(END), 36
    for i in range(count):
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Preview cancelled")
        require(data.startswith(SYNC, pos))
        next_pos = data.find(SYNC, pos + 4, min(end, pos + FRAME + 4))
        if next_pos < 0:
            next_pos = end
        require(14 <= next_pos - pos <= FRAME)
        out.write(data[pos:next_pos].ljust(FRAME, b"\0"))
        pos = next_pos
    require(pos == end)
    return rate, samples


def decode(path, target, cancel=None):
    from studio_media import ffmpeg
    require(path.stat().st_size <= LIMIT)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        packed = Path(tmp)/"voice.mp2"
        with packed.open("wb") as stream:
            rate, samples = unpack(path.read_bytes(), stream, cancel)
        pcm = Path(tmp)/"voice.wav"
        # FFmpeg's mp3 demuxer also reads Layer II. Keep the samples and assign
        # the CRI clock before trimming the encoder lead-in and trailing padding.
        ffmpeg(["-xerror","-f","mp3","-protocol_whitelist","file","-i",str(packed),
                "-map","0:a:0","-af",f"asetrate={rate},atrim=start_sample={LEAD}:end_sample={LEAD+samples}",
                "-c:a","pcm_s16le",str(pcm)],cancel=cancel)
        with wave.open(str(pcm),"rb") as wav:
            require((wav.getframerate(),wav.getnframes(),wav.getnchannels(),wav.getsampwidth()) ==
                    (rate,samples,1,2))
        pcm.replace(target)
