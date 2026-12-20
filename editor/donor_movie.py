"""Select the original soundtrack of a local movie. No network protocols or game process."""
import hashlib
from pathlib import Path
import json
import struct
import subprocess
import tempfile
import wave
from studio_media import ffmpeg,media_tool
from editor_text import tr


def check(ok,why):
    if not ok:
        raise ValueError(why)


def extension(header):
    if header[4:8]==b"ftyp":
        return ".mp4"
    for tag,suffix in ((b"CRID",".usm"),(b"KB2",".bk2"),(b"BIK",".bik"),
                       (b"\x30\x26\xb2\x75",".wmv"),(b"PAMF",".pam"),(b"\0\0\1\xba",".sfd")):
        if header.startswith(tag):
            return suffix
    raise ValueError("Video · "+header[:8].hex())


def pac_movie(source,entry,dest,label):
    """DW_PACK streams independently decoded, validated blocks to the temporary file."""
    path = (source.root/entry.archive).resolve(strict=True)
    check(path.is_relative_to(source.root) and 16<=entry.size<=512<<20,"DW_PACK movie")
    digest = source.tables[entry.archive]["headerAndTableSha256"]
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        output = Path(tmp)/"movie"
        with output.open("wb") as stream:
            result = subprocess.run([source.cli,"dw-pack","stream",path,digest,str(entry.index)],
                        stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.PIPE,timeout=120,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        check(result.returncode==0,result.stderr.decode("utf8","replace")[:320] or "DW_PACK movie")
        check(output.stat().st_size==entry.size,"DW_PACK movie length")
        with output.open("rb") as stream:
            ext = extension(stream.read(16))
            stream.seek(0)
            tag = hashlib.file_digest(stream,"sha256").hexdigest()[:16]
        target = dest/(label+"-"+tag+ext)
        output.replace(target)
    return dict(path=str(target),size=entry.size)


def arguments(path):
    fmt = {".usm":"usm",".mp4":"mov",".pam":"mpeg",".sfd":"mpeg",
           ".bk2":"bink",".bik":"bink",".wmv":"asf"}.get(path.suffix.lower())
    check(fmt,"Video format")
    return ["-protocol_whitelist","file","-f",fmt,"-i",str(path)]


def tracks(path):
    task = subprocess.run([media_tool("ffprobe"),"-v","error",*arguments(path),
        "-show_entries","stream=codec_type,index,codec_name,duration,width,height,sample_rate,channels:stream_tags=language,title",
        "-of","json"],stdin=subprocess.DEVNULL,capture_output=True,timeout=60,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    check(task.returncode==0,task.stderr.decode("utf8","replace")[:320] or "Video")
    streams = json.loads(task.stdout)["streams"]
    check(any(row["codec_type"]=="video" for row in streams) and len(streams)<=64,"Video stream")
    return [s for s in streams if s["codec_type"]=="audio"]


def describe(rows):
    result = {}
    for number,s in enumerate(rows):
        codec = (s.get("codec_name") or "ADX").upper()
        tags = s.get("tags",{})
        title = f"{number+1}   ·   {codec}   ·   {s.get('sample_rate','?')} Hz   ·   {s.get('channels','?')} "+tr("кан.","ch.")
        for k in ("language","title"):
            value = tags.get(k)
            if value and value!="und" and value.isprintable():
                title += "   ·   "+value[:96]
        result[str(number)] = title
    return dict(waves=result,video=True)


def adx_packets(stream,size,track):
    """The mk2 and Victory @SFA headers omit audio_codec. Validate the ADX frames directly."""
    from sound_banks import table
    pos = written = 0
    trailer = b""
    info = None
    while pos<size:
        header = stream.read(32)
        check(len(header)==32,"USM packet")
        tag,n,skip,pad,channel,kind = struct.unpack_from(">4sIHHBxxB",header)
        check(24<=skip<=n and pad<=n-skip and pos+8+n<=size,"USM packet size")
        if tag==b"@SFA" and channel==track and kind in (0,1):
            count = n-skip-pad
            check(0<count<=8<<20,"USM audio size")
            stream.seek(pos+8+skip)
            payload = stream.read(count)
            check(len(payload)==count,"USM audio")
            if kind==1:
                check(info is None and not written,"USM audio header")
                info, = table(payload)
            else:
                if not written:
                    check(info and len(payload)>=24 and payload.startswith(b"\x80\x00"),"ADX header")
                    length,codec,block,bits,ch,rate,samples = struct.unpack_from(">H4BII",payload,2)
                    check(20<=length<=len(payload)-4 and payload[length-2:length+4]==b"(c)CRI"
                          and (codec,block,bits)==(3,18,4) and ch in (1,2) and 8000<=rate<=96000 and samples>0
                          and (ch,rate,samples)==(info["num_channels"],info["sampling_rate"],info["total_samples"]),
                          "USM ADX parameters")
                    extent = length+4+((samples+31)//32)*block*ch
                    check(extent<=512<<20,"USM audio limit")
                # The optional CRI end record is one block, even in stereo.
                # A demuxer may interpret it as half a stereo frame.
                nbytes = min(count,extent-written)
                trailer += payload[nbytes:]
                check(len(trailer)<=18,"USM ADX trailer size")
                if nbytes:
                    written += nbytes
                    yield payload[:nbytes]
        pos += 8+n
        stream.seek(pos)
    check(pos==size and written and written==extent and trailer in (b"",b"\x80\x01\x00\x0e"+bytes(14)),
          "USM audio stream")


def selected(path,rows,index,temp,cancel):
    if index<0:
        return [],[]
    check(index<len(rows),"Audio track")
    if rows[index].get("codec_name"):
        return [],["-map",f"0:a:{index}"]
    check(path.suffix.lower()==".usm","Unknown soundtrack")
    audio = Path(temp)/"stream.adx"
    filters = []
    with path.open("rb") as original,audio.open("wb") as dest:
        for chunk in adx_packets(original,path.stat().st_size,index):
            if cancel is not None and cancel.is_set():
                raise InterruptedError("Preview cancelled")
            if not dest.tell():
                samples, = struct.unpack_from(">I",chunk,12)
                if samples%32:
                    filters = ["-af",f"atrim=end_sample={samples}"]
            dest.write(chunk)
    return ["-protocol_whitelist","file","-f","adx","-i",str(audio)],["-map","1:a:0",*filters]


def prepare(root,path,dest,track,cancel=None):
    """-1 first available, -2 list, -3 silent, 0..63 selected, 65536+N audio only."""
    from donor_media import bink_movie,video_options
    rows = tracks(path)
    if track==-2:
        return describe(rows)
    audio_only = 65536<=track<65600
    check(track in (-1,-3) or 0<=track<64 or audio_only,"Movie selection")
    index = track-65536 if audio_only else track
    if index==-1:
        index = 0 if rows else -1
    elif index==-3:
        index = -1
    check(index<0 or index<len(rows),"Movie track")
    tag = "silent" if index<0 else f"a{index:02}"
    suffix = ".wav" if audio_only else ".mp4"
    dest.mkdir(parents=True,exist_ok=True)
    target = dest/(path.stem+"-"+tag+suffix)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        output = Path(tmp)/("preview"+suffix)
        extra,mapping = selected(path,rows,index,tmp,cancel)
        result = {}
        if audio_only:
            ffmpeg([*arguments(path),*extra,*mapping,"-vn","-c:a","pcm_s16le","-ar","48000",str(output)],cancel=cancel)
            with wave.open(str(output),"rb") as pcm:
                check(pcm.getnframes()>0 and pcm.getsampwidth()==2,"Soundtrack PCM")
                result["seconds"] = pcm.getnframes()/pcm.getframerate()
        else:
            result["video"] = True
            if path.suffix.lower()==".bk2":
                result["seconds"] = bink_movie(root,path,output,cancel,audio=index)
            else:
                ffmpeg(["-fflags","+genpts",*arguments(path),*extra,"-map","0:v:0",*mapping,
                        *video_options(output)],cancel=cancel)
        check(output.is_file() and output.stat().st_size>0,"Video preview")
        output.replace(target)
    return dict(result,path=str(target),size=target.stat().st_size)
