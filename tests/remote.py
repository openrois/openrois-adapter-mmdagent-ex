"""A scripted Plugin_Remote server for the unit tests: it plays no part of MMDAgent-EX.

It does only what a real MMDAgent-EX was seen to do with every message: send it back to
every client. Anything else it sends, a test asks for, with ``emit`` or with ``on``. So
the unit tests check how the adapter reacts to lines, and ``tests/integration`` checks
which lines a real MMDAgent-EX sends.

The lines below were recorded from MMDAgent-EX with the Example content, model ``0``, on
2026-12-02.
"""

from __future__ import annotations

import asyncio
import contextlib
from types import TracebackType

#: A speech begins: after the echo of ``SYNTH_START|0|...``.
SPEECH_STARTED = (
    "SYNTH_EVENT_START|0",
    "LIPSYNC_START|0|h,95,a,110,i,120",
    "LIPSYNC_EVENT_START|0",
)
#: A speech ends, on its own or after ``SYNTH_STOP|0``.
SPEECH_ENDED = ("SYNTH_EVENT_STOP|0", "LIPSYNC_EVENT_STOP|0")
#: The reaction motion begins: after the echo of ``MOTION_ADD|0|openrois_reaction|...``.
MOTION_STARTED = ("MOTION_EVENT_ADD|0|openrois_reaction",)
#: The reaction motion ends.
MOTION_ENDED = ("MOTION_EVENT_DELETE|0|openrois_reaction",)


class ScriptedRemote:
    """A TCP server on ``host`` that echoes every line, and sends what a test scripts.

    Args:
        host: Where it listens.
        port: The port, or 0 for a free one.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.host = host
        self.port = port
        #: Every line a client sent, in order.
        self.received: list[str] = []
        self._rules: list[tuple[str, tuple[str, ...]]] = []
        self._server: asyncio.Server | None = None
        self._clients: set[asyncio.StreamWriter] = set()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, self.host, self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Close the server and every client, as when MMDAgent-EX quits."""
        for writer in list(self._clients):
            writer.close()
        self._clients.clear()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def __aenter__(self) -> ScriptedRemote:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.stop()

    def on(self, prefix: str, *lines: str) -> None:
        """Send ``lines`` after the echo of every received line that starts with ``prefix``."""
        self._rules.append((prefix, lines))

    def emit(self, *lines: str) -> None:
        """Send ``lines`` to every client."""
        for line in lines:
            data = line.encode("utf-8") + b"\n"
            for writer in list(self._clients):
                with contextlib.suppress(Exception):
                    writer.write(data)

    def lines(self, prefix: str) -> list[str]:
        """The received lines that start with ``prefix``."""
        return [line for line in self.received if line.startswith(prefix)]

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.add(writer)
        try:
            while line := await reader.readline():
                message = line.decode("utf-8").rstrip("\r\n")
                if not message:
                    continue
                self.received.append(message)
                self.emit(message)
                for prefix, lines in self._rules:
                    if message.startswith(prefix):
                        self.emit(*lines)
        except ConnectionError:
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
