"""Keep one temporary song available across page reloads."""

import json
import re
import shutil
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
        self.directory = tempfile.TemporaryDirectory(prefix="autolyrics-")
        self.folder = Path(self.directory.name)
        self.status: dict[str, object] = {"progress": 0, "label": "Importing audio"}
        self.cancelled = threading.Event()
        self.done = threading.Event()

    def cancel(self) -> None:
        self.cancelled.set()
        if self.done.is_set():
            return
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


current: Session | None = None


def cancel_session(key: str | None = None) -> None:
    global current
    with lock:
        session = current
        if session is None or (key is not None and session.key != key):
            return
        session.cancel()
    session.done.wait()
    with lock:
        if current is session:
            session.directory.cleanup()
            current = None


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
        if self.path in ("/status", "/mix", "/vocals"):
            return self.resume(key)
        if self.path != TRANSCRIBE_PATH:
            return self.send(HTTPStatus.NOT_FOUND)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or not 0 < int(length) <= MAX_UPLOAD_MB * 1024**2:
            return self.send(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                f"Choose a file under {MAX_UPLOAD_MB} MB.".encode(),
            )
        self.transcribe(key, int(length))

    def resume(self, key: str) -> None:
        with lock:
            session = current
            if not session or session.key != key or session.cancelled.is_set():
                return self.send(HTTPStatus.NOT_FOUND, b"Song expired. Import it again.")
            if self.path == "/status":
                return self.send(
                    HTTPStatus.OK, json.dumps(session.status).encode(), "application/json"
                )
            if "words" not in session.status:
                return self.send(HTTPStatus.CONFLICT)
            filename = artifacts.MIX if self.path == "/mix" else artifacts.VOCALS
            audio = (session.folder / filename).open("rb")
        with audio:
            self.send(HTTPStatus.OK, None, "audio/wav")
            shutil.copyfileobj(audio, self.wfile, DOWNLOAD_CHUNK_BYTES)

    def transcribe(self, key: str, length: int) -> None:
        global current
        with lock:
            if current:
                if not current.done.is_set():
                    return self.send(
                        HTTPStatus.CONFLICT, b"Another song is processing. Try again shortly."
                    )
                current.directory.cleanup()
            current = session = Session(key, self.connection)
        try:
            self.connection.settimeout(SOCKET_TIMEOUT_SECONDS)
            if not self.receive_upload(session.folder, session, length):
                return
            session.status = {"progress": 1, "label": "Preparing audio"}
            # Acknowledge the upload, then keep working independently of the browser.
            try:
                self.send(HTTPStatus.ACCEPTED)
            except ConnectionError:
                pass
            result = self.run_job(session.folder, session)
            if result is not None:
                session.status = result
        except (ConnectionError, TimeoutError):
            pass
        finally:
            if "progress" in session.status:
                session.status = {"error": "Processing interrupted. Please try again."}
            session.done.set()

    def receive_upload(self, folder: Path, session: Session, remaining: int) -> bool:
        with (folder / artifacts.UPLOAD).open("wb") as target:
            while remaining:
                chunk = self.rfile.read(min(UPLOAD_CHUNK_BYTES, remaining))
                if not chunk or session.cancelled.is_set():
                    return False
                target.write(chunk)
                remaining -= len(chunk)
        return True

    def run_job(self, folder: Path, session: Session) -> dict[str, object] | None:
        channel = engine.start()
        finished = False
        try:
            channel.send(folder)
            while not session.cancelled.is_set():
                if not channel.poll(POLL_SECONDS):
                    continue
                message = channel.recv()
                if "ready" in message:
                    # A replacement worker finished loading after a cancellation.
                    continue
                if "progress" in message:
                    session.status = message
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
