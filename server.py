"""Single-use transcription requests. No song library or persistent upload paths."""
import json, os, re, select, signal, socket, subprocess, sys, tempfile, threading, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

ROOT=Path(__file__).resolve().parent
lock=threading.Lock()
current=None

class Session:
    def __init__(self,key,connection):
        self.key=key
        self.connection=connection
        self.cancelled=threading.Event()
        self.done=threading.Event()

    def cancel(self):
        self.cancelled.set()
        try:self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:pass

class Handler(BaseHTTPRequestHandler):
    def send(self,code,data=b'',mime='text/plain'):
        self.send_response(code)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type',mime)
        if data is not None:self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        if data:self.wfile.write(data)

    def do_GET(self):
        if self.path!='/':return self.send(404)
        self.send(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')

    def do_POST(self):
        global current
        origin=self.headers.get('Origin')
        host=self.headers.get('Host')
        if self.headers.get('X-Lyric')!='1' or (origin and origin not in ('http://'+host,'https://'+host)):
            return self.send(403)
        key=self.headers.get('X-Session','')
        if not re.fullmatch('[0-9a-f]{32}',key):return self.send(400)
        if self.path=='/cancel':
            with lock:
                old=current
                if old and old.key==key:old.cancel()
                else:old=None
            if old:old.done.wait()
            return self.send(204)
        if self.path!='/transcribe':return self.send(404)
        length=self.headers.get('Content-Length','')
        if not length.isdigit() or not 0<int(length)<=512*1024**2:
            return self.send(413,b'Choose a file under 512 MB.')
        session=Session(key,self.connection)
        with lock:
            if current:return self.send(409,b'Another song is processing. Try again shortly.')
            current=session
        try:
            self.connection.settimeout(60)
            with tempfile.TemporaryDirectory(prefix='lyricsync-') as directory:
                self.process(Path(directory),session,int(length))
        except (ConnectionError,TimeoutError):pass
        finally:
            with lock:
                current=None
                session.done.set()

    def event(self,**data):
        self.wfile.write(json.dumps(data).encode()+b'\n')

    def process(self,folder,session,remaining):
        with (folder/'input').open('wb') as target:
            while remaining:
                chunk=self.rfile.read(min(262144,remaining))
                if not chunk or session.cancelled.is_set():return
                target.write(chunk)
                remaining-=len(chunk)
        self.send(200,None,'application/octet-stream')
        self.event(progress=1,label='Starting audio engine')
        proc=subprocess.Popen([sys.executable,'-u',str(ROOT/'worker.py'),str(folder)],
                              start_new_session=True,stdout=subprocess.PIPE,bufsize=0)
        try:
            while not session.cancelled.is_set():
                ready,_,_=select.select([proc.stdout,self.connection],[],[],.15)
                if self.connection in ready:return
                if proc.stdout not in ready:continue
                line=proc.stdout.readline()
                if not line:break
                self.wfile.write(line)
            if session.cancelled.is_set():return
            if proc.wait()!=0:
                self.event(error='Could not process the audio. Check the format and vocal level.')
                return
            # Progress JSON lines end with metadata, followed by exactly one PCM WAV.
            stem=folder/'vocals.wav'
            self.event(**json.loads((folder/'result').read_text()),size=stem.stat().st_size)
            with stem.open('rb') as f:
                while chunk:=f.read(131072):
                    if session.cancelled.is_set():return
                    self.wfile.write(chunk)
        finally:
            if proc.poll() is None:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                proc.wait()
            proc.stdout.close()

if __name__=='__main__':
    port=int(os.getenv('LYRIC_PORT','8765'))
    url=f'http://127.0.0.1:{port}'
    try:http=ThreadingHTTPServer((os.getenv('LYRIC_HOST','127.0.0.1'),port),Handler)
    except OSError:
        if '--open' in sys.argv:webbrowser.open(url)
        raise
    def stop(*args):
        with lock:
            old=current
            if old:old.cancel()
        if old:old.done.wait()
        raise SystemExit()
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,stop)
    print(url,flush=True)
    if '--open' in sys.argv:webbrowser.open(url)
    http.serve_forever()
