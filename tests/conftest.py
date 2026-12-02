"""A scripted Plugin_Remote server, and an engine that hosts the components with a client."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import pytest
from openrois.components.core import Component
from openrois.engine import Engine, Session
from openrois.interfaces.catalog import METHODS_BY_NAME
from pydantic import BaseModel

from openrois_adapter_mmdagent_ex.components import MMDAgentExConnection
from tests.remote import ScriptedRemote

VOICES = {"mei_voice_normal": "ja", "slt_voice_normal": "en", "slt_voice_fast": "en"}


@pytest.fixture
async def remote() -> AsyncIterator[ScriptedRemote]:
    """A scripted Plugin_Remote server on a free port of 127.0.0.1."""
    async with ScriptedRemote() as server:
        yield server


@pytest.fixture
def connection(remote: ScriptedRemote) -> MMDAgentExConnection:
    """A connection to the scripted server, which retries quickly."""
    return MMDAgentExConnection(remote.host, remote.port, retry=0.05)


@dataclass
class Client:
    """A started engine and a connected client that bound its components."""

    engine: Engine
    refs: dict[str, str]
    notifications: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    session: Session | None = None

    async def call(self, method: str, **params: Any) -> dict[str, Any]:
        assert self.session is not None
        model = METHODS_BY_NAME[method].params.model_validate(params)
        result = await self.engine.handle(self.session, method, model)
        dumped: dict[str, Any] = result.model_dump(mode="json")
        return dumped

    def sent(self, method: str) -> list[dict[str, Any]]:
        return [params for name, params in self.notifications if name == method]

    async def completed(self, command_id: str, timeout: float = 5.0) -> str:
        """Wait for the completion of a command and return its status."""
        async with asyncio.timeout(timeout):
            while True:
                for params in self.sent("rois.command.completed"):
                    if params["command_id"] == command_id:
                        status: str = params["status"]
                        return status
                await asyncio.sleep(0.005)

    async def execute(self, name: str, command_type: str) -> str:
        """Start a command, and return the command id the engine assigned."""
        unit = {"component_ref": self.refs[name], "command_type": command_type}
        result = await self.call("rois.command.execute", command_unit_list=[unit])
        assert result["return_code"] == "OK", result
        [assigned] = result["command_unit_list"]
        command_id: str = assigned["command_id"]
        return command_id

    async def run(self, name: str, command_type: str) -> str:
        """Run a command until it ends, and return its status."""
        return await self.completed(await self.execute(name, command_type))

    async def set(self, name: str, **values: object) -> str:
        """Set parameters, and return the status of the change, or BAD_PARAMETER."""
        parameters = [
            {"name": k, "data_type_ref": "", "value": v if isinstance(v, str) else json.dumps(v)}
            for k, v in values.items()
        ]
        result = await self.call(
            "rois.command.set_parameter", component_ref=self.refs[name], parameters=parameters
        )
        if result["return_code"] == "BAD_PARAMETER":
            return "BAD_PARAMETER"
        assert result["return_code"] == "OK", result
        return await self.completed(result["command_id"])

    async def query(self, name: str, query_type: str) -> dict[str, str]:
        """The results of a query, by name."""
        condition = f"component_ref = '{self.refs[name]}'"
        result = await self.call("rois.query.query", query_type=query_type, condition=condition)
        assert result["return_code"] == "OK", result
        return {r["name"]: r["value"] for r in result["results"]}

    async def bind(self, name: str) -> None:
        result = await self.call("rois.command.bind", component_ref=self.refs[name])
        assert result["return_code"] == "OK", result

    async def status(self, name: str) -> str:
        return (await self.query(name, "component_status"))["status"]


type Host = Callable[..., Awaitable[Client]]


@pytest.fixture
async def host() -> AsyncIterator[Host]:
    """Host components in a started engine. The engines stop after the test."""
    engines: list[Engine] = []

    async def start(components: Mapping[str, Component], engine_id: str = "mmdagent-ex") -> Client:
        engine = Engine(engine_id)
        refs = {name: engine.add_component(name, c) for name, c in components.items()}
        await engine.start()
        engines.append(engine)
        client = Client(engine, refs)

        def notify(method: str, params: BaseModel) -> None:
            client.notifications.append((method, params.model_dump(mode="json")))

        client.session = engine.open_session(notify)
        connected = await client.call("rois.system.connect")
        assert connected["return_code"] == "OK", connected
        for name in refs:
            await client.bind(name)
        return client

    yield start
    for engine in engines:
        await engine.stop()


async def eventually(check: Callable[[], bool], timeout: float = 3.0) -> None:
    """Wait until ``check`` holds."""
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)
