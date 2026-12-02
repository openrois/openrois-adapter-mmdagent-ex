"""The shared connection: status, reconnection, and what a lost MMDAgent-EX does."""

from __future__ import annotations

import pytest

from openrois_adapter_mmdagent_ex.components import (
    MMDAgentExConnection,
    MMDAgentExSpeechSynthesis,
    MMDAgentExSystemInformation,
    message_field,
)
from tests.conftest import VOICES, Host, eventually
from tests.remote import SPEECH_STARTED, ScriptedRemote


async def test_the_components_report_error_until_mmdagent_answers(host: Host) -> None:
    server = ScriptedRemote()
    await server.start()
    port = server.port
    await server.stop()  # Nothing listens on the port yet.

    connection = MMDAgentExConnection("127.0.0.1", port, retry=0.05)
    client = await host({"speech_synthesis": MMDAgentExSpeechSynthesis(connection, "0", VOICES)})
    assert await client.status("speech_synthesis") == "ERROR"

    async with ScriptedRemote(port=port):
        await connection.wait_connected(3.0)
        assert await client.status("speech_synthesis") == "READY"


async def test_a_lost_mmdagent_raises_error_and_the_adapter_reconnects(
    host: Host, remote: ScriptedRemote, connection: MMDAgentExConnection
) -> None:
    client = await host(
        {
            "system_information": MMDAgentExSystemInformation(connection),
            "speech_synthesis": MMDAgentExSpeechSynthesis(connection, "0", VOICES),
        }
    )
    await connection.wait_connected(3.0)
    assert await client.status("speech_synthesis") == "READY"
    status = await client.query("system_information", "engine_status")
    assert status["status"] == "READY"
    assert client.sent("rois.system.notify_error") == []

    port = remote.port
    await remote.stop()
    await eventually(lambda: not connection.is_connected)
    assert await client.status("speech_synthesis") == "ERROR"
    await eventually(lambda: len(client.sent("rois.system.notify_error")) >= 2)

    async with ScriptedRemote(port=port):
        await connection.wait_connected(3.0)
        assert await client.status("speech_synthesis") == "READY"


async def test_a_speech_ends_with_error_when_mmdagent_quits(
    host: Host, remote: ScriptedRemote, connection: MMDAgentExConnection
) -> None:
    remote.on("SYNTH_START|0|", *SPEECH_STARTED)
    component = MMDAgentExSpeechSynthesis(connection, "0", VOICES)
    client = await host({"speech_synthesis": component})
    await connection.wait_connected(3.0)
    await client.set("speech_synthesis", speech_text="long")
    command_id = await client.execute("speech_synthesis", "start")
    await eventually(lambda: bool(remote.lines("SYNTH_START")))
    await remote.stop()
    assert await client.completed(command_id) == "ERROR"


async def test_send_refuses_a_line_break(connection: MMDAgentExConnection) -> None:
    with pytest.raises(ValueError):
        await connection.send("KEY|1\nKEY|2")


def test_message_field_keeps_one_field() -> None:
    assert message_field(" a|b\n c\r\nd  ") == "a b c d"
