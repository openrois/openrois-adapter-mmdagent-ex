"""The components against a real MMDAgent-EX with the Example content.

These tests check what the unit tests only script: the messages and events of a real
MMDAgent-EX, and that the default settings fit the Example content.
"""

from __future__ import annotations

import asyncio
import re

from openrois_adapter_mmdagent_ex.cli import MMDAgentExConfig
from openrois_adapter_mmdagent_ex.components import (
    MMDAgentExConnection,
    MMDAgentExReaction,
    MMDAgentExSpeechSynthesis,
    MMDAgentExSystemInformation,
    Motion,
)
from tests.conftest import Client, Host, eventually
from tests.integration.conftest import RealMMDAgentEx, content, listen_port, ready

VOICES = {"mei_voice_normal": "ja", "slt_voice_normal": "en"}
MOTIONS = {
    "bow": Motion("motions/action/ojigi.vmd", "FULL"),
    "smile": Motion("gene/motion/03_smile.vmd"),
    "missing": Motion("motions/action/no_such_motion.vmd"),
}
#: Below the 5 s that ``Client.completed`` waits by default, so a start that gets no
#: answer ends with ERROR within the wait.
START_TIMEOUT = 3.0


async def avatar(host: Host, real: RealMMDAgentEx) -> Client:
    client = await host(
        {
            "system_information": MMDAgentExSystemInformation(real.connection),
            "speech_synthesis": MMDAgentExSpeechSynthesis(
                real.connection, "0", VOICES, start_timeout=START_TIMEOUT
            ),
            "reaction": MMDAgentExReaction(
                real.connection, "0", MOTIONS, start_timeout=START_TIMEOUT
            ),
        }
    )
    await ready(real)
    return client


# -- The default settings fit the Example content ---------------------------------------


def test_the_default_voices_and_motions_exist_in_the_content() -> None:
    folder = content().parent
    config = MMDAgentExConfig()
    definitions = "\n".join(p.read_text() for p in (*folder.glob("*.ojt"), *folder.glob("*.fph")))
    missing = [
        v for v in config.speech_synthesis.voices if not re.search(rf"^{v}\s", definitions, re.M)
    ]
    assert missing == []
    files = [m.file for m in config.reaction.motions.values()]
    assert [f for f in files if not (folder / f).is_file()] == []


def test_the_content_serves_plugin_remote_on_the_default_port() -> None:
    mdf = content()
    assert re.search(r"^\s*Plugin_Remote_EnableServer\s*=\s*true", mdf.read_text(), re.M)
    assert f"127.0.0.1:{listen_port(mdf)}" == MMDAgentExConfig().robot_address


# -- SpeechSynthesis --------------------------------------------------------------------


async def test_a_japanese_speech_runs_to_its_end(host: Host, mmdagent_ex: RealMMDAgentEx) -> None:
    client = await avatar(host, mmdagent_ex)
    assert await client.status("speech_synthesis") == "READY"
    await client.set("speech_synthesis", speech_text="こんにちは。")
    assert await client.run("speech_synthesis", "start") == "OK"
    assert mmdagent_ex.lines("SYNTH_EVENT_START|0")
    assert mmdagent_ex.lines("SYNTH_EVENT_STOP|0")


async def test_an_english_speech_in_quotes_runs_to_its_end(
    host: Host, mmdagent_ex: RealMMDAgentEx
) -> None:
    client = await avatar(host, mmdagent_ex)
    await client.set("speech_synthesis", speech_text="Hello there, how are you?", language="en")
    assert await client.run("speech_synthesis", "start") == "OK"
    [start] = mmdagent_ex.lines("SYNTH_START|0")
    assert start == 'SYNTH_START|0|slt_voice_normal|"Hello there, how are you?"'


async def test_stop_cuts_a_speech_off(host: Host, mmdagent_ex: RealMMDAgentEx) -> None:
    client = await avatar(host, mmdagent_ex)
    await client.set("speech_synthesis", speech_text="あいうえお" * 20)
    command_id = await client.execute("speech_synthesis", "start")
    await eventually(lambda: bool(mmdagent_ex.lines("SYNTH_EVENT_START|0")), timeout=10.0)
    assert await client.run("speech_synthesis", "stop") == "OK"
    assert await client.completed(command_id, timeout=5.0) == "ABORT"
    await eventually(lambda: bool(mmdagent_ex.lines("SYNTH_EVENT_STOP|0")), timeout=5.0)


async def test_synth_stop_when_nothing_speaks_sends_nothing_back(
    host: Host, mmdagent_ex: RealMMDAgentEx
) -> None:
    client = await avatar(host, mmdagent_ex)
    await mmdagent_ex.connection.send("SYNTH_STOP|0")
    await asyncio.sleep(2.0)
    assert mmdagent_ex.lines("SYNTH_EVENT_STOP|0") == []
    # And a speech after it still runs as usual.
    await client.set("speech_synthesis", speech_text="はい。")
    assert await client.run("speech_synthesis", "start") == "OK"


async def test_a_voice_the_content_lacks_ends_with_error(
    host: Host, mmdagent_ex: RealMMDAgentEx
) -> None:
    connection = mmdagent_ex.connection
    speech = MMDAgentExSpeechSynthesis(connection, "0", {"nobody_voice": "ja"}, start_timeout=3.0)
    client = await host({"speech_synthesis": speech})
    await ready(mmdagent_ex)
    await client.set("speech_synthesis", speech_text="こんにちは。")
    assert await client.run("speech_synthesis", "start") == "ERROR"
    assert mmdagent_ex.lines("SYNTH_EVENT_START|0") == []


# -- Reaction ---------------------------------------------------------------------------


async def test_a_motion_played_once_ends_with_motion_event_delete(
    host: Host, mmdagent_ex: RealMMDAgentEx
) -> None:
    client = await avatar(host, mmdagent_ex)
    assert await client.set("reaction", reaction_ref="smile") == "OK"
    command_id = await client.execute("reaction", "start")
    assert await client.completed(command_id, timeout=20.0) == "OK"  # smile runs 10 s
    assert mmdagent_ex.lines("MOTION_EVENT_ADD|0|openrois_reaction")
    assert mmdagent_ex.lines("MOTION_EVENT_DELETE|0|openrois_reaction")


async def test_stop_cuts_a_motion_off(host: Host, mmdagent_ex: RealMMDAgentEx) -> None:
    client = await avatar(host, mmdagent_ex)
    command_id = await client.execute("reaction", "start")  # bow
    await eventually(lambda: bool(mmdagent_ex.lines("MOTION_EVENT_ADD|0|openrois_reaction")))
    assert await client.run("reaction", "stop") == "OK"
    assert await client.completed(command_id, timeout=5.0) == "ABORT"


async def test_a_motion_file_the_content_lacks_ends_with_error(
    host: Host, mmdagent_ex: RealMMDAgentEx
) -> None:
    client = await avatar(host, mmdagent_ex)
    assert await client.set("reaction", reaction_ref="missing") == "OK"
    assert await client.run("reaction", "start") == "ERROR"


# -- The connection ---------------------------------------------------------------------


async def test_a_second_client_comes_and_goes_without_stopping_mmdagent_ex(
    host: Host, mmdagent_ex: RealMMDAgentEx
) -> None:
    """Plugin_Remote takes a second client, and keeps serving the first after it leaves.

    On Linux this needs the fix for the disconnect crash. Without it MMDAgent-EX exits,
    and with only ``glfwWaitThread`` restored it stops answering the first client.
    """
    client = await avatar(host, mmdagent_ex)
    other = MMDAgentExConnection(mmdagent_ex.connection.host, mmdagent_ex.connection.port)
    await other.open()
    try:
        await other.wait_connected(10.0)
        assert mmdagent_ex.connection.is_connected
    finally:
        await other.close()
    await asyncio.sleep(2.0)
    assert mmdagent_ex.is_running, "MMDAgent-EX exited when the second client left"
    await client.set("speech_synthesis", speech_text="はい。")
    assert await client.run("speech_synthesis", "start") == "OK"
