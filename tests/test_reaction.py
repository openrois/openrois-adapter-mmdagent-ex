"""Reaction against a scripted Plugin_Remote server."""

from __future__ import annotations

import json

from openrois_adapter_mmdagent_ex.components import MMDAgentExConnection, MMDAgentExReaction, Motion
from tests.conftest import Client, Host, eventually
from tests.remote import MOTION_ENDED, MOTION_STARTED, ScriptedRemote

MOTIONS = {"bow": Motion("bow.vmd", "FULL"), "smile": Motion("smile.vmd")}


async def reaction(host: Host, connection: MMDAgentExConnection) -> Client:
    component = MMDAgentExReaction(connection, "0", MOTIONS, start_timeout=0.5)
    client = await host({"reaction": component})
    await connection.wait_connected(3.0)
    return client


async def test_start_plays_the_first_reaction_by_default(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    remote.on("MOTION_ADD|0|", *MOTION_STARTED, *MOTION_ENDED)
    client = await reaction(host, connection)
    assert await client.run("reaction", "start") == "OK"
    assert remote.lines("MOTION_ADD") == ["MOTION_ADD|0|openrois_reaction|bow.vmd|FULL|ONCE"]


async def test_reaction_ref_picks_the_motion(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    remote.on("MOTION_ADD|0|", *MOTION_STARTED, *MOTION_ENDED)
    client = await reaction(host, connection)
    assert await client.set("reaction", reaction_ref="smile") == "OK"
    assert await client.run("reaction", "start") == "OK"
    assert remote.lines("MOTION_ADD") == ["MOTION_ADD|0|openrois_reaction|smile.vmd|PART|ONCE"]


async def test_stop_ends_the_motion(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    remote.on("MOTION_ADD|0|", *MOTION_STARTED)
    remote.on("MOTION_DELETE|0|", *MOTION_ENDED)
    client = await reaction(host, connection)
    command_id = await client.execute("reaction", "start")
    await eventually(lambda: bool(remote.lines("MOTION_ADD")))
    assert await client.run("reaction", "stop") == "OK"
    assert await client.completed(command_id, timeout=1.0) == "ABORT"
    assert remote.lines("MOTION_DELETE") == ["MOTION_DELETE|0|openrois_reaction"]


async def test_an_unknown_reaction_is_refused(host: Host, connection: MMDAgentExConnection) -> None:
    client = await reaction(host, connection)
    assert await client.set("reaction", reaction_ref="dance") == "BAD_PARAMETER"


async def test_a_motion_that_never_begins_ends_with_error(
    host: Host, connection: MMDAgentExConnection, remote: ScriptedRemote
) -> None:
    """As for a motion file the content lacks: MMDAgent-EX sends back only the echo."""
    client = await reaction(host, connection)
    assert await client.run("reaction", "start") == "ERROR"
    assert len(remote.lines("MOTION_ADD")) == 1


async def test_available_reactions_lists_them_in_order(
    host: Host, connection: MMDAgentExConnection
) -> None:
    client = await reaction(host, connection)
    result = await client.query("reaction", "available_reactions")
    assert json.loads(result["available_reactions"]) == ["bow", "smile"]
