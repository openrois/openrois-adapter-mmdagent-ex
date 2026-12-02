"""SpeechSynthesis against a scripted Plugin_Remote server."""

from __future__ import annotations

import asyncio
import json

from openrois_adapter_mmdagent_ex.components import MMDAgentExConnection, MMDAgentExSpeechSynthesis
from tests.conftest import VOICES, Client, Host, eventually
from tests.remote import SPEECH_ENDED, SPEECH_STARTED, ScriptedRemote


async def speech(host: Host, connection: MMDAgentExConnection) -> Client:
    component = MMDAgentExSpeechSynthesis(connection, "0", VOICES, start_timeout=0.5)
    client = await host({"speech_synthesis": component})
    await connection.wait_connected(3.0)
    return client


def speaks_at_once(remote: ScriptedRemote) -> None:
    """Every speech begins and ends as soon as it is asked for."""
    remote.on("SYNTH_START|0|", *SPEECH_STARTED, *SPEECH_ENDED)


async def test_start_lasts_until_the_speech_ends(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    remote.on("SYNTH_START|0|", *SPEECH_STARTED)
    client = await speech(host, connection)
    assert await client.set("speech_synthesis", speech_text="こんにちは") == "OK"
    command_id = await client.execute("speech_synthesis", "start")
    await eventually(lambda: bool(remote.lines("SYNTH_START")))
    await asyncio.sleep(0.1)
    assert command_id not in [p["command_id"] for p in client.sent("rois.command.completed")]
    remote.emit(*SPEECH_ENDED)
    assert await client.completed(command_id) == "OK"
    assert remote.lines("SYNTH_START") == ['SYNTH_START|0|mei_voice_normal|"こんにちは"']


async def test_language_picks_its_first_voice_and_character_a_voice(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    speaks_at_once(remote)
    client = await speech(host, connection)
    await client.set("speech_synthesis", speech_text="Hello there", language="en")
    assert await client.run("speech_synthesis", "start") == "OK"
    await client.set("speech_synthesis", character="slt_voice_fast")
    assert await client.run("speech_synthesis", "start") == "OK"
    assert remote.lines("SYNTH_START") == [
        'SYNTH_START|0|slt_voice_normal|"Hello there"',
        'SYNTH_START|0|slt_voice_fast|"Hello there"',
    ]


async def test_the_text_is_one_message_field(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    speaks_at_once(remote)
    client = await speech(host, connection)
    await client.set("speech_synthesis", speech_text='a|b\nc "d"')
    assert await client.run("speech_synthesis", "start") == "OK"
    assert remote.lines("SYNTH_START") == ["SYNTH_START|0|mei_voice_normal|\"a b c 'd'\""]


async def test_stop_cuts_the_speech_off(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    remote.on("SYNTH_START|0|", *SPEECH_STARTED)
    remote.on("SYNTH_STOP|0", *SPEECH_ENDED)
    client = await speech(host, connection)
    await client.set("speech_synthesis", speech_text="long")
    command_id = await client.execute("speech_synthesis", "start")
    await eventually(lambda: bool(remote.lines("SYNTH_START")))
    assert await client.run("speech_synthesis", "stop") == "OK"
    assert await client.completed(command_id, timeout=1.0) == "ABORT"
    assert remote.lines("SYNTH_STOP") == ["SYNTH_STOP|0"]


async def test_a_new_start_cuts_the_previous_one_off(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    remote.on("SYNTH_START|0|", *SPEECH_STARTED)
    remote.on("SYNTH_STOP|0", *SPEECH_ENDED)
    client = await speech(host, connection)
    await client.set("speech_synthesis", speech_text="long")
    first = await client.execute("speech_synthesis", "start")
    await eventually(lambda: len(remote.lines("SYNTH_START")) == 1)
    await client.set("speech_synthesis", speech_text="short")
    second = await client.execute("speech_synthesis", "start")
    assert await client.completed(first) == "ABORT"
    await eventually(lambda: len(remote.lines("SYNTH_START")) == 2)
    remote.emit(*SPEECH_ENDED)
    assert await client.completed(second) == "OK"
    assert remote.lines("SYNTH_STOP") == ["SYNTH_STOP|0"]


async def test_an_unknown_voice_or_language_is_refused(
    host: Host, connection: MMDAgentExConnection
) -> None:
    client = await speech(host, connection)
    assert await client.set("speech_synthesis", character="nobody") == "BAD_PARAMETER"
    assert await client.set("speech_synthesis", language="fr") == "BAD_PARAMETER"


async def test_a_speech_that_never_begins_ends_with_error(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    """As for a voice the content lacks: MMDAgent-EX sends back only the echo."""
    client = await speech(host, connection)
    await client.set("speech_synthesis", speech_text="hello")
    assert await client.run("speech_synthesis", "start") == "ERROR"
    assert remote.lines("SYNTH_START") == ['SYNTH_START|0|mei_voice_normal|"hello"']


async def test_an_empty_text_ends_with_error(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    client = await speech(host, connection)
    assert await client.run("speech_synthesis", "start") == "ERROR"
    assert remote.lines("SYNTH_START") == []


async def test_the_queries_list_the_voices_and_their_languages(
    host: Host, connection: MMDAgentExConnection
) -> None:
    client = await speech(host, connection)
    voices = await client.query("speech_synthesis", "available_voices")
    assert json.loads(voices["characters"]) == list(VOICES)
    languages = await client.query("speech_synthesis", "synthesizable_languages")
    assert json.loads(languages["languages"]) == ["en", "ja"]


def test_the_default_language_is_that_of_the_first_voice() -> None:
    component = MMDAgentExSpeechSynthesis(MMDAgentExConnection(), "0", {"slt_voice_normal": "en"})
    [language] = [p for p in component.rois_profile().parameter_profiles if p.name == "language"]
    assert language.default_value == "en"
