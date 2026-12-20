"""Repackage the single-sample FSB5 streams used by Super Neptunia RPG."""
from functools import lru_cache
from struct import pack, unpack_from
import subprocess
import zlib


def check(ok, field):
    if not ok:
        raise ValueError("FSB5 · "+field)


def _crc_table():
    # Ogg pages use a non-reflected CRC, with neither initial nor final XOR.
    for i in range(256):
        x = i << 24
        for _ in range(8):
            x = ((x << 1) ^ (0x04c11db7 if x & 0x80000000 else 0)) & 0xffffffff
        yield x


_CRC = tuple(_crc_table())


def _page(index, granule, packets, flags=0):
    segments = bytearray()
    for packet in packets:
        full, last = divmod(len(packet), 255)
        segments += b"\xff"*full + bytes([last])
    check(0 < len(segments) <= 255, "Ogg segments")
    page = bytearray(pack("<4sBBQIIIB", b"OggS", 0, flags, granule, 1, index, 0, len(segments)))
    page += segments
    page += b"".join(packets)
    crc = 0
    for c in page:
        crc = ((crc << 8) & 0xffffffff) ^ _CRC[(crc >> 24) ^ c]
    page[22:26] = pack("<I", crc)
    return page


@lru_cache(maxsize=8)
def _headers(channels, rate, checksum):
    """Generate standard Vorbis headers locally. No FMOD or shipped setup data."""
    from studio_media import media_tool
    quality = {(1, 0xd6e0bbd4): "5.1", (2, 0x6d39bf3e): "9"}.get((channels, checksum))
    check(quality is not None and rate == 44100, f"Vorbis setup {checksum:08x}")
    cmd = [media_tool("ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "s16le",
           "-ar", str(rate), "-ac", str(channels), "-i", "pipe:0", "-c:a", "libvorbis",
           "-q:a", quality, "-f", "ogg", "pipe:1"]
    result = subprocess.run(cmd, input=bytes(256), capture_output=True, timeout=20,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    check(not result.returncode, "FFmpeg · libvorbis · "+result.stderr.decode("utf8", "replace")[:200])
    raw = result.stdout
    pos = 0
    packets = []
    packet = bytearray()
    while len(packets) < 3:
        check(pos+27 <= len(raw) and raw[pos:pos+4] == b"OggS", "Ogg header")
        n = raw[pos+26]
        lengths = raw[pos+27:pos+27+n]
        pos += 27+n
        for length in lengths:
            packet += raw[pos:pos+length]
            pos += length
            if length < 255:
                packets.append(bytes(packet))
                packet.clear()
    first, comment, setup = packets[:3]
    check(first.startswith(b"\x01vorbis") and len(first) == 30 and first[28] == 0xb8 and
          comment.startswith(b"\x03vorbis") and setup.startswith(b"\x05vorbis") and
          zlib.crc32(setup) == checksum, "libvorbis setup mismatch")
    return _page(0, 0, [first], 2)+_page(1, 0, [comment, setup])


def _vorbis(data, channels, rate, samples, checksum):
    out = bytearray(_headers(channels, rate, checksum))
    pos = granule = previous = segments = 0
    packets = []
    page = 2
    while pos+2 <= len(data):
        n = unpack_from("<H", data, pos)[0]
        if not n:
            break
        pos += 2
        check(pos+n <= len(data) and n < 65025 and not data[pos] & 1, "Vorbis packet")
        packet = data[pos:pos+n]
        pos += n
        # Both verified codebooks have just the two modes (256/2048 samples).
        current = 2048 if packet[0] & 2 else 256
        # A separate preroll page establishes time zero even for short lines.
        if packets and (page == 2 or segments+1+n//255 > 255 or len(packets) >= 48) and granule < samples:
            out += _page(page, granule, packets)
            page += 1
            packets = []
            segments = 0
        if previous:
            granule += (previous+current)//4
        previous = current
        packets.append(packet)
        segments += 1+n//255
        check(segments <= 255, "Vorbis duration")
    check(packets and granule >= samples and not any(data[pos:]), "Vorbis tail")
    out += _page(page, samples, packets, 4)
    return bytes(out)


def decode(raw, channels, rate, duration):
    check(68 <= len(raw) <= 128 << 20 and raw[:4] == b"FSB5", "header")
    version, tracks, size, names, n, mode = unpack_from("<6I", raw, 4)
    start = 60+size+names
    check(version == tracks == 1 and size >= 8 and 0 < n <= len(raw)-start, "length")
    flags, high = unpack_from("<II", raw, 60)
    samples = high >> 2
    check(channels in (1, 2) and rate == 44100 and flags >> 5 == channels-1 and
          (flags >> 1) & 15 == 8 and not high & 3 and 0 < samples <= 1800*rate and
          abs(samples-rate*duration) <= 2, "AudioClip")
    pos = 68
    checksum = None
    while flags & 1:
        check(pos+4 <= 60+size, "metadata")
        flags = unpack_from("<I", raw, pos)[0]
        length = (flags >> 1) & 0xffffff
        pos += 4
        check(pos+length <= 60+size, "metadata bounds")
        if flags >> 25 == 11:
            check(length >= 8, "Vorbis metadata")
            checksum = unpack_from("<I", raw, pos)[0]
        pos += length
    data = raw[start:start+n]
    if mode == 15:
        check(checksum is not None, "Vorbis setup")
        return _vorbis(data, channels, rate, samples, checksum)
    if mode == 7:
        # IMA/Xbox has exactly 64 samples per block. IMA/WAV would insert one.
        block = 36*channels
        fmt = pack("<HHIIHHHH", 0x69, channels, rate, rate*block//64, block, 4, 2, 64)
        check(samples % 64 == 0, "IMA blocks")
        length = samples//64*block
    elif mode == 2:
        fmt = pack("<HHIIHH", 1, channels, rate, rate*channels*2, channels*2, 16)
        length = samples*channels*2
    else:
        raise ValueError("FSB5 codec "+str(mode))
    check(length <= n, "sample length")
    body = (b"WAVEfmt "+pack("<I", len(fmt))+fmt+b"fact"+pack("<II", 4, samples)+
            b"data"+pack("<I", length)+data[:length])
    return b"RIFF"+pack("<I", len(body))+body
