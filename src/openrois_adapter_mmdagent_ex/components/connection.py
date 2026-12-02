"""The connection of the MMDAgent-EX components to one running MMDAgent-EX.

MMDAgent-EX serves its message bus over TCP through Plugin_Remote, with these lines in
the content's .mdf::

    Plugin_Remote_EnableServer=true
    Plugin_Remote_ListenPort=50001

Each line the adapter sends becomes a message inside MMDAgent-EX, and every message on
MMDAgent-EX's bus comes back as a line, so the components see the events of what they
asked for, such as ``SYNTH_EVENT_STOP|0`` after ``SYNTH_START|0|...``.

The components of one MMDAgent-EX share one ``MMDAgentExConnection``, a ``Resource`` the
engine opens before the first of them connects. It keeps trying to reach MMDAgent-EX
every ``retry`` seconds, so the adapter and MMDAgent-EX start in any order. While it is
not connected it raises ERROR, which every component that uses it reports, and it clears
the error once MMDAgent-EX answers.

A component that waits for an event opens a ``Listener`` with ``listen()`` before it
sends its message, and reads the lines that arrive after that in their order. A lost
connection ends every wait with ``ConnectionError``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Iterator

from openrois.components.core import Resource
from openrois.interfaces.common import ComponentStatus

logger = logging.getLogger(__name__)

#: The longest line read from MMDAgent-EX, in bytes. Longer lines end the connection.
LINE_LIMIT = 1024 * 1024


def message_field(text: str) -> str:
    """Text made safe for one field of a message: no field separator, no line break.

    MMDAgent-EX separates the fields of a message with ``|`` and messages with a line
    break, so both become spaces.
    """
    return " ".join(text.replace("|", " ").split())


class Listener:
    """The lines MMDAgent-EX sends after the listener opened, in their order."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[str | BaseException] = asyncio.Queue()

    def put(self, item: str | BaseException) -> None:
        self._queue.put_nowait(item)

    async def get(self) -> str:
        """The next line.

        Raises:
            ConnectionError: The connection to MMDAgent-EX was lost meanwhile.
        """
        item = await self._queue.get()
        if isinstance(item, BaseException):
            raise item
        return item

    async def wait_for(self, *messages: str) -> str:
        """Skip lines until one of ``messages`` arrives, and return it.

        Raises:
            ConnectionError: The connection to MMDAgent-EX was lost meanwhile.
        """
        while True:
            line = await self.get()
            if line in messages:
                return line


class MMDAgentExConnection(Resource):
    """One TCP connection to the Plugin_Remote server of one MMDAgent-EX.

    Args:
        host: The host MMDAgent-EX runs on.
        port: ``Plugin_Remote_ListenPort`` of the content.
        retry: Seconds between two attempts to reach MMDAgent-EX.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 50001, *, retry: float = 3.0) -> None:
        self.host = host
        self.port = port
        self.retry = retry
        self._writer: asyncio.StreamWriter | None = None
        self._listeners: set[Listener] = set()
        self._task: asyncio.Task[None] | None = None
        self._connected = asyncio.Event()

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def is_connected(self) -> bool:
        return self._writer is not None

    async def open(self) -> None:
        self.raise_status(ComponentStatus.ERROR, f"Not connected to MMDAgent-EX at {self.address}")
        self._task = asyncio.create_task(self._run(), name=f"mmdagent-ex {self.address}")

    async def close(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def wait_connected(self, timeout: float | None = None) -> None:
        """Wait until the connection is up. For tests and start-up scripts."""
        async with asyncio.timeout(timeout):
            await self._connected.wait()

    async def send(self, message: str) -> None:
        """Send one message to MMDAgent-EX.

        Raises:
            ConnectionError: MMDAgent-EX is not connected.
            ValueError: The message holds a line break.
        """
        if "\n" in message or "\r" in message:
            raise ValueError("A message to MMDAgent-EX must be one line")
        writer = self._writer
        if writer is None:
            raise ConnectionError(f"Not connected to MMDAgent-EX at {self.address}")
        logger.debug("-> %s", message)
        writer.write(message.encode("utf-8") + b"\n")
        await writer.drain()

    @contextlib.contextmanager
    def listen(self) -> Iterator[Listener]:
        """A listener for the lines that arrive while the block runs."""
        listener = Listener()
        self._listeners.add(listener)
        try:
            yield listener
        finally:
            self._listeners.discard(listener)

    # -- Internals ---------------------------------------------------------------------

    async def _run(self) -> None:
        reported = False
        while True:
            try:
                reader, writer = await asyncio.open_connection(
                    self.host, self.port, limit=LINE_LIMIT
                )
            except OSError as exc:
                if not reported:
                    logger.warning(
                        "No MMDAgent-EX at %s (%s). Trying again every %.1f s",
                        self.address,
                        exc.strerror or exc,
                        self.retry,
                    )
                    reported = True
                await asyncio.sleep(self.retry)
                continue
            reported = False
            logger.info("Connected to MMDAgent-EX at %s", self.address)
            self._writer = writer
            self._connected.set()
            self.clear_status()
            reason = "MMDAgent-EX closed the connection"
            try:
                while line := await reader.readline():
                    self._dispatch(line.decode("utf-8", errors="replace").rstrip("\r\n"))
            except (OSError, ValueError) as exc:
                reason = f"The connection to MMDAgent-EX failed: {exc}"
            finally:
                self._writer = None
                self._connected.clear()
                writer.close()
                with contextlib.suppress(Exception):
                    await writer.wait_closed()
                for listener in self._listeners:
                    listener.put(ConnectionError(reason))
            logger.warning("%s. Trying again every %.1f s", reason, self.retry)
            self.raise_status(ComponentStatus.ERROR, f"{reason} ({self.address})")
            await asyncio.sleep(self.retry)

    def _dispatch(self, line: str) -> None:
        if not line:
            return
        logger.debug("<- %s", line)
        for listener in self._listeners:
            listener.put(line)
