"""Line-oriented Spine preview. One selected resource, one process, bounded batches."""
import json
import sys
from super_rpg import SuperRPG, playback


def serve(source, archive, name, index, commands, output):
    source.choose(archive, name, index)
    for line in commands:
        try:
            if len(line) > 32768:
                raise ValueError("Spine · request size")
            args = json.loads(line)
            start, count = args.get("start", 0), args.get("count", 1)
            if type(start) is not int or type(count) is not int or not 1 <= count <= 12:
                raise ValueError("Spine · frame range")
            reply = playback(source, archive, name, index, args.get("clip"), start, count, args.get("skin"))
        except Exception as error:
            reply = dict(error=str(error)[:512] or type(error).__name__)
        print(json.dumps(reply, separators=(",", ":"), allow_nan=False), file=output, flush=True)


if __name__ == "__main__":
    root, archive, name, index = sys.argv[1:]
    serve(SuperRPG(root), archive, name, int(index), sys.stdin.buffer, sys.stdout)
