"""A real MMDAgent-EX, launched for each test with the content named by the environment.

The tests in this folder run only when two variables are set, and are skipped otherwise:

- ``OPENROIS_TEST_MMDAGENT_EX``: the MMDAgent-EX executable, such as
  ``~/repos/mmdagent-ex/MMDAgent-EX/Release/MMDAgent-EX``.
- ``OPENROIS_TEST_MMDAGENT_EX_CONTENT``: the ``.mdf`` of the Example content, with
  ``Plugin_Remote_EnableServer=true``.

MMDAgent-EX opens a window and plays sound, so it needs a display (or ``xvfb-run``).
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import signal
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from openrois_adapter_mmdagent_ex.components import MMDAgentExConnection
from tests.conftest import Host

BINARY = os.environ.get("OPENROIS_TEST_MMDAGENT_EX", "")
CONTENT = os.environ.get("OPENROIS_TEST_MMDAGENT_EX_CONTENT", "")

#: Seconds MMDAgent-EX gets to open its port, and to load the virtual avatar after that.
LAUNCH_TIMEOUT = 60.0
SETTLE = 3.0


def content() -> Path:
    """The ``.mdf`` of the content, or a skip of the test."""
    if not BINARY or not CONTENT:
        pytest.skip("Set OPENROIS_TEST_MMDAGENT_EX and OPENROIS_TEST_MMDAGENT_EX_CONTENT")
    return Path(CONTENT).expanduser().resolve()


def listen_port(mdf: Path) -> int:
    match = re.search(r"^\s*Plugin_Remote_ListenPort\s*=\s*(\d+)", mdf.read_text(), re.M)
    return int(match.group(1)) if match else 50001


@dataclass
class RealMMDAgentEx:
    """A running MMDAgent-EX, and every line it sent since the connection opened."""

    process: asyncio.subprocess.Process
    connection: MMDAgentExConnection
    content: Path
    received: list[str] = field(default_factory=list)

    def lines(self, prefix: str) -> list[str]:
        return [line for line in self.received if line.startswith(prefix)]

    @property
    def is_running(self) -> bool:
        return self.process.returncode is None


@pytest.fixture
async def mmdagent_ex(host: Host) -> AsyncIterator[RealMMDAgentEx]:
    """MMDAgent-EX with the content, and a connection the engine of the test opens.

    The test hosts its components on ``mmdagent_ex.connection`` and calls ``ready()``.
    Asking for ``host`` makes MMDAgent-EX stop before the engines close the connection.
    """
    del host
    mdf = content()
    process = await asyncio.create_subprocess_exec(
        str(Path(BINARY).expanduser()),
        str(mdf),
        cwd=str(Path(BINARY).expanduser().parent),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    connection = MMDAgentExConnection("127.0.0.1", listen_port(mdf), retry=0.5)
    real = RealMMDAgentEx(process, connection, mdf)

    async def record() -> None:
        with connection.listen() as listener:
            while True:
                with contextlib.suppress(ConnectionError):
                    real.received.append(await listener.get())

    recorder = asyncio.create_task(record())
    try:
        yield real
    finally:
        recorder.cancel()
        # Stop MMDAgent-EX before the connection closes: on Linux, a build without the
        # disconnect fix exits anyway when a Plugin_Remote client goes away.
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                await asyncio.wait_for(process.wait(), 10.0)
            except TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                await process.wait()


async def ready(real: RealMMDAgentEx) -> None:
    """Wait until MMDAgent-EX answers, then give it time to load the virtual avatar."""
    await real.connection.wait_connected(LAUNCH_TIMEOUT)
    await asyncio.sleep(SETTLE)
