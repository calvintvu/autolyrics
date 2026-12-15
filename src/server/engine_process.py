"""Manage the single audio worker shared by sequential uploads."""

import os
import signal
import subprocess
import sys
from multiprocessing import Pipe
from multiprocessing.connection import Connection
from pathlib import Path


class EngineProcess:
    def __init__(self) -> None:
        self.process: subprocess.Popen[bytes] | None = None
        self.channel: Connection | None = None

    def start(self) -> Connection:
        if self.process is not None and self.process.poll() is None and self.channel:
            return self.channel
        self.close()
        self.channel, child = Pipe()
        # Only explicit pipe messages reach the browser. Library logs stay in the terminal.
        with child:
            fd = child.fileno()
            self.process = subprocess.Popen(
                [sys.executable, "-u", "-m", "src.server.worker", str(fd)],
                cwd=Path(__file__).resolve().parents[2],
                pass_fds=(fd,),
                start_new_session=True,
            )
        return self.channel

    def preload(self) -> None:
        try:
            if not self.start().recv().get("ready"):
                raise RuntimeError("Unexpected response from audio worker.")
        except (EOFError, OSError) as exc:
            raise SystemExit("Audio models failed to load. Check the worker output above.") from exc

    def close(self) -> None:
        if self.channel:
            self.channel.close()
            self.channel = None
        if self.process:
            if self.process.poll() is None:
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            self.process.wait()
            self.process = None
