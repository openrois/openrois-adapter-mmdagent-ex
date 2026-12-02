"""What SpeechSynthesis and Reaction share: one MMDAgent-EX action from start to end.

Both components start an action with one message, learn that MMDAgent-EX began it from
one event, wait for the event that ends it, and cut it off with another message. A
``start`` that ``stop`` or a new ``start`` cancels sends the stopping message, unless
``stop`` already did, and waits a moment for the end event, so the next action never
reads the end of the previous one.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass

from openrois.components.core import CommandFailed
from openrois.interfaces.service import CompletedStatus

from openrois_adapter_mmdagent_ex.components.connection import Listener, MMDAgentExConnection

#: How long a cut-off action waits for MMDAgent-EX to confirm the end, in seconds.
HALT_TIMEOUT = 2.0


@dataclass(frozen=True)
class Action:
    """The messages of one action in MMDAgent-EX."""

    start: str
    started: str
    ended: str
    halt: str
    #: What to tell the client when ``started`` does not come.
    hint: str


class ActionRunner:
    """Runs one action at a time on one connection."""

    def __init__(self, connection: MMDAgentExConnection, start_timeout: float) -> None:
        self._connection = connection
        self._start_timeout = start_timeout
        self._current: Action | None = None
        self._halted = False

    async def run(self, action: Action) -> None:
        """Send the action and wait for its end.

        Raises:
            CommandFailed: MMDAgent-EX is not connected, did not start the action in
                time, or the connection was lost meanwhile.
        """
        with self._connection.listen() as listener:
            self._current, self._halted = action, False
            ended = False
            try:
                await self._connection.send(action.start)
                try:
                    async with asyncio.timeout(self._start_timeout):
                        await listener.wait_for(action.started)
                except TimeoutError:
                    raise CommandFailed(
                        CompletedStatus.ERROR,
                        f"MMDAgent-EX did not start within {self._start_timeout:g} s. "
                        + action.hint,
                    ) from None
                await listener.wait_for(action.ended)
                ended = True
            except ConnectionError as exc:
                ended = True
                raise CommandFailed(CompletedStatus.ERROR, str(exc)) from exc
            except asyncio.CancelledError:
                if not ended:
                    await asyncio.shield(self._halt(action, listener))
                raise
            finally:
                self._current = None

    async def halt(self) -> None:
        """Cut off the running action. The stop handler calls it before the engine
        cancels the start."""
        action = self._current
        if action is None or self._halted:
            return
        self._halted = True
        with contextlib.suppress(ConnectionError):
            await self._connection.send(action.halt)

    async def _halt(self, action: Action, listener: Listener) -> None:
        if not self._halted:
            self._halted = True
            with contextlib.suppress(ConnectionError):
                await self._connection.send(action.halt)
        with contextlib.suppress(TimeoutError, ConnectionError):
            async with asyncio.timeout(HALT_TIMEOUT):
                await listener.wait_for(action.ended)
