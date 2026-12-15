"""One process per upload. stdout is a stream of progress events."""
import json
import sys
from pathlib import Path

def report(progress,label):
    print(json.dumps(dict(progress=int(progress),label=label)),flush=True)

def run(folder):
    import soundfile as sf
    from predict import separate,recognize,audio,emissions,align
    separate(folder,report)
    raw=recognize(folder,report)
    report(84,'Aligning words to vocals')
    y=audio(folder)
    words=align(folder,raw,y,emissions(folder,y))
    info=sf.info(folder/'mix.wav')
    (folder/'result').write_text(json.dumps(dict(words=words,frames=info.frames)))

if __name__=='__main__':
    try:
        run(Path(sys.argv[1]))
    except ValueError as exc:
        print(json.dumps(dict(error=str(exc))),flush=True)
        sys.exit(1)
