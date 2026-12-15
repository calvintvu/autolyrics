"""Single-use transcription requests. No song library or persistent upload paths."""

import json
import re
import select
import socket
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

from beartype import beartype

from src import artifacts
from src.server.engine_process import EngineProcess

MAX_UPLOAD_MB = 512
UPLOAD_CHUNK_BYTES = 256 * 1024
DOWNLOAD_CHUNK_BYTES = 128 * 1024
SOCKET_TIMEOUT_SECONDS = 60
POLL_SECONDS = 0.15
SESSION_KEY = re.compile(r"[0-9a-f]{32}")
CANCEL_PATH = "/cancel"
TRANSCRIBE_PATH = "/transcribe"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = PROJECT_ROOT / "src" / "web"
STATIC_FILES = {
    "/": (WEB_DIR / "index.html", "text/html"),
    "/styles.css": (WEB_DIR / "styles.css", "text/css"),
    **{f"/{module.name}": (module, "text/javascript") for module in WEB_DIR.glob("*.js")},
}
lock = threading.Lock()
engine = EngineProcess()


@beartype
class Session:
    def __init__(self, key: str, connection: socket.socket) -> None:
        self.key = key
        self.connection = connection
        self.cancelled = threading.Event()
        self.done = threading.Event()

    def cancel(self) -> None:
        self.cancelled.set()
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


current: Session | None = None


def cancel_session(key: str | None = None) -> None:
    with lock:
        session = current
        if session is None or (key is not None and session.key != key):
            return
        session.cancel()
    session.done.wait()


@beartype
class Handler(BaseHTTPRequestHandler):
    def send(self, code: int, data: bytes | None = b"", mime: str = "text/plain") -> None:
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", mime)
        if data is not None:
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self) -> None:
        asset = STATIC_FILES.get(urlsplit(self.path).path)
        if asset is None:
            return self.send(HTTPStatus.NOT_FOUND)
        path, mime = asset
        self.send(HTTPStatus.OK, path.read_bytes(), f"{mime}; charset=utf-8")

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if self.headers.get("X-Lyric") != "1" or (
            origin and origin not in ("http://" + host, "https://" + host)
        ):
            return self.send(HTTPStatus.FORBIDDEN)
        key = self.headers.get("X-Session", "")
        if not SESSION_KEY.fullmatch(key):
            return self.send(HTTPStatus.BAD_REQUEST)
        if self.path == CANCEL_PATH:
            cancel_session(key)
            return self.send(HTTPStatus.NO_CONTENT)
        if self.path != TRANSCRIBE_PATH:
            return self.send(HTTPStatus.NOT_FOUND)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or not 0 < int(length) <= MAX_UPLOAD_MB * 1024**2:
            return self.send(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                f"Choose a file under {MAX_UPLOAD_MB} MB.".encode(),
            )
        self.transcribe(key, int(length))

    def transcribe(self, key: str, length: int) -> None:
        global current
        session = Session(key, self.connection)
        with lock:
            if current:
                return self.send(
                    HTTPStatus.CONFLICT, b"Another song is processing. Try again shortly."
                )
            current = session
        try:
            self.connection.settimeout(SOCKET_TIMEOUT_SECONDS)
            with tempfile.TemporaryDirectory(prefix="autolyrics-") as directory:
                folder = Path(directory)
                if self.receive_upload(folder, session, length):
                    self.process(folder, session)
        except (ConnectionError, TimeoutError):
            pass
        finally:
            with lock:
                current = None
                session.done.set()

    def event(self, **data: object) -> None:
        self.wfile.write(json.dumps(data).encode() + b"\n")

    def receive_upload(self, folder: Path, session: Session, remaining: int) -> bool:
        with (folder / artifacts.UPLOAD).open("wb") as target:
            while remaining:
                chunk = self.rfile.read(min(UPLOAD_CHUNK_BYTES, remaining))
                if not chunk or session.cancelled.is_set():
                    return False
                target.write(chunk)
                remaining -= len(chunk)
        return True

    def process(self, folder: Path, session: Session) -> None:
        self.send(HTTPStatus.OK, None, "application/octet-stream")
        self.event(progress=1, label="Preparing audio")
        result = self.run_job(folder, session)
        if result is None:
            return
        if "error" in result:
            self.event(**result)
        else:
            self.send_result(folder, session, result)

    def run_job(self, folder: Path, session: Session) -> dict[str, object] | None:
        channel = engine.start()
        finished = False
        try:
            channel.send(folder)
            while not session.cancelled.is_set():
                ready, _, _ = select.select([channel, self.connection], [], [], POLL_SECONDS)
                if self.connection in ready:
                    return None
                if channel not in ready:
                    continue
                message = channel.recv()
                if "ready" in message:
                    # A replacement worker finished loading after a cancellation.
                    continue
                if "progress" in message:
                    self.event(**message)
                    continue
                finished = True
                return message
            return None
        except (EOFError, BrokenPipeError, ConnectionResetError):
            if session.cancelled.is_set():
                return None
            return {"error": "Audio processing was interrupted. Please try again."}
        finally:
            # Kill unfinished jobs before the temporary directory is removed.
            if not finished:
                engine.close()
                engine.start()

    def send_result(self, folder: Path, session: Session, result: dict[str, object]) -> None:
        # Progress JSON lines end with metadata, followed by exactly one PCM WAV.
        stem = folder / artifacts.VOCALS
        self.event(**result, size=stem.stat().st_size)
        with stem.open("rb") as audio:
            while chunk := audio.read(DOWNLOAD_CHUNK_BYTES):
                if session.cancelled.is_set():
                    return
                self.wfile.write(chunk)
