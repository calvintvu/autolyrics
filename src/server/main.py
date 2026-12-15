"""Start the local autolyrics server."""

import os
import signal
import sys
import webbrowser
from http.server import ThreadingHTTPServer
from types import FrameType

from beartype import beartype

from src.server.handler import Handler, cancel_session, engine

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def main() -> None:
    port = int(os.getenv("LYRIC_PORT", str(DEFAULT_PORT)))
    url = f"http://{DEFAULT_HOST}:{port}"
    try:
        http = ThreadingHTTPServer((os.getenv("LYRIC_HOST", DEFAULT_HOST), port), Handler)
    except OSError:
        if "--open" in sys.argv:
            webbrowser.open(url)
        raise

    @beartype
    def stop(_signum: int, _frame: FrameType | None) -> None:
        cancel_session()
        raise SystemExit()

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    with http:
        try:
            engine.preload()
            print(url, flush=True)
            if "--open" in sys.argv:
                webbrowser.open(url)
            http.serve_forever()
        finally:
            engine.close()


if __name__ == "__main__":
    main()
