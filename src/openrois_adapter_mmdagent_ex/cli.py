"""The ``openrois-adapter-mmdagent-ex`` command: one MMDAgent-EX behind an OpenRoIS gateway.

The adapter builds an ``Engine`` with the three components of one MMDAgent-EX
virtual avatar, shares one connection to MMDAgent-EX's Plugin_Remote server between them,
and serves the engine to a gateway with ``WsClient``::

    openrois-adapter-mmdagent-ex --config adapter.yaml

The components are ``<engine id>/system_information``, ``<engine id>/speech_synthesis``
and ``<engine id>/reaction``. ``robot_address`` is where MMDAgent-EX listens,
``host:port``. While MMDAgent-EX does not answer, the components report ERROR, and the
adapter connects again once it is back.

The settings come from the engine's adapter loader: the defaults of ``MMDAgentExConfig``,
then ``adapter.yaml`` (named by ``--config`` or ``OPENROIS_ADAPTER_CONFIG``), then the
``OPENROIS_ADAPTER_*`` environment variables, then the flags. The environment and the
flags set only the gateway URL, the engine id, the address of MMDAgent-EX and the log
level, and the environment also sets the token for a gateway that authenticates,
``OPENROIS_ADAPTER_GATEWAY_TOKEN``, which has no flag. Everything else comes from the file.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Mapping, Sequence
from typing import Literal

from openrois.engine import Engine, WsClient
from openrois.engine.config import AdapterConfig, ConfigError, load_adapter_config
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from openrois_adapter_mmdagent_ex.components import (
    MMDAgentExConnection,
    MMDAgentExReaction,
    MMDAgentExSpeechSynthesis,
    MMDAgentExSystemInformation,
    Motion,
)

logger = logging.getLogger("openrois_adapter_mmdagent_ex")

DESCRIPTION = "Serve one MMDAgent-EX virtual avatar to an OpenRoIS gateway."

#: Where MMDAgent-EX listens unless the settings say otherwise.
DEFAULT_ADDRESS = "127.0.0.1:50001"


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConnectionSettings(_Section):
    """How the adapter reaches MMDAgent-EX."""

    retry: float = Field(default=3.0, gt=0, description="Seconds between two attempts.")
    start_timeout: float = Field(
        default=10.0,
        gt=0,
        description="Seconds a start waits for MMDAgent-EX to begin a speech or a motion.",
    )


class SpeechSettings(_Section):
    """The SpeechSynthesis component."""

    voices: dict[str, str] = Field(
        default={
            "mei_voice_normal": "ja",
            "mei_voice_happy": "ja",
            "slt_voice_normal": "en",
            "slt_voice_fast": "en",
        },
        min_length=1,
        description="The voice names of the content, each with its ISO 639-1 language.",
    )


class MotionSettings(_Section):
    """One reaction: a motion file of the content."""

    file: str = Field(min_length=1, description="The .vmd file, relative to the content.")
    mode: Literal["PART", "FULL"] = Field(
        default="PART", description="PART moves only the bones the file has keys for."
    )


class ReactionSettings(_Section):
    """The Reaction component."""

    motions: dict[str, MotionSettings] = Field(
        default={
            "bow": MotionSettings(file="motions/action/ojigi.vmd", mode="FULL"),
            "smile": MotionSettings(file="gene/motion/03_smile.vmd"),
        },
        min_length=1,
        description="The reactions by name. The first is the default.",
    )


class MMDAgentExConfig(AdapterConfig):
    """The settings of one MMDAgent-EX adapter, one section per component.

    ``robot_address`` is where MMDAgent-EX's Plugin_Remote server listens, ``host:port``.
    ``model`` is the model alias of the virtual avatar in the content, ``0`` in the Example.
    """

    engine_id: str = "mmdagent-ex"
    robot_address: str | None = DEFAULT_ADDRESS
    model: str = Field(default="0", min_length=1, description="The model alias.")
    connection: ConnectionSettings = ConnectionSettings()
    speech_synthesis: SpeechSettings = SpeechSettings()
    reaction: ReactionSettings = ReactionSettings()

    @field_validator("model")
    @classmethod
    def _one_field(cls, value: str) -> str:
        if "|" in value or any(c.isspace() for c in value):
            raise ValueError("must not contain '|' or spaces")
        return value

    @model_validator(mode="after")
    def _address(self) -> MMDAgentExConfig:
        self.host_and_port()
        return self

    def host_and_port(self) -> tuple[str, int]:
        """The host and the port of ``robot_address``.

        Raises:
            ValueError: The address is not ``host:port`` with a port from 1 to 65535.
        """
        address = self.robot_address or DEFAULT_ADDRESS
        host, sep, port = address.rpartition(":")
        if not sep or not host or not port.isdigit() or not 1 <= int(port) <= 65535:
            raise ValueError(f"robot_address must be host:port, such as {DEFAULT_ADDRESS}")
        return host.strip("[]"), int(port)


def build_engine(config: MMDAgentExConfig) -> Engine:
    """The engine of one MMDAgent-EX, with its three components on one connection."""
    host, port = config.host_and_port()
    connection = MMDAgentExConnection(host, port, retry=config.connection.retry)
    timeout = config.connection.start_timeout
    engine = Engine(config.engine_id)
    engine.add_component("system_information", MMDAgentExSystemInformation(connection))
    engine.add_component(
        "speech_synthesis",
        MMDAgentExSpeechSynthesis(
            connection, config.model, config.speech_synthesis.voices, start_timeout=timeout
        ),
    )
    engine.add_component(
        "reaction",
        MMDAgentExReaction(
            connection,
            config.model,
            {
                name: Motion(file=motion.file, mode=motion.mode)
                for name, motion in config.reaction.motions.items()
            },
            start_timeout=timeout,
        ),
    )
    return engine


def load_config(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None
) -> MMDAgentExConfig:
    """The settings, from the defaults, adapter.yaml, the environment and the flags.

    Raises:
        ConfigError: The file cannot be read or a setting is invalid.
        SystemExit: For an unknown flag or ``--help``.
    """
    return load_adapter_config(
        MMDAgentExConfig,
        argv,
        os.environ if environ is None else environ,
        description=DESCRIPTION,
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Load the settings and serve the gateway until Ctrl+C."""
    try:
        config = load_config(argv)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    logging.basicConfig(
        level=config.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    WsClient(build_engine(config), config.gateway_url, token=config.gateway_token).run()
