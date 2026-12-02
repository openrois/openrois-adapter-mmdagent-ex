"""Reaction for an MMDAgent-EX virtual avatar.

``reaction_ref`` names a reaction of the settings, each a motion file (.vmd) of the
content. ``start`` plays it once on the virtual avatar and ends when it ends: it sends
``MOTION_ADD|<model>|openrois_reaction|<file>|<PART or FULL>|ONCE`` and completes OK on
``MOTION_EVENT_DELETE|<model>|openrois_reaction``, which MMDAgent-EX sends when a motion
played once is over. ``stop``, or a new ``start``, ends it with
``MOTION_DELETE|<model>|openrois_reaction``, and the start ends with ABORT.

The reaction plays on top of what the content's script plays, such as a looping idle
motion: a PART motion moves only the bones it has keys for. MMDAgent-EX reads the file
relative to the content's folder.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from openrois.components.core import CommandFailed, Component, command, component, query
from openrois.interfaces.components import REACTION_PROFILE
from openrois.interfaces.service import CompletedStatus

from openrois_adapter_mmdagent_ex.components._command import Action, ActionRunner
from openrois_adapter_mmdagent_ex.components.connection import MMDAgentExConnection, message_field

#: The motion alias of the reaction in MMDAgent-EX.
MOTION_ALIAS = "openrois_reaction"


@dataclass(frozen=True)
class Motion:
    """One reaction: a motion file of the content, and how it plays.

    ``PART`` moves only the bones the file has keys for, over the virtual avatar's other
    motions. ``FULL`` moves every bone.
    """

    file: str
    mode: Literal["PART", "FULL"] = "PART"


@component(REACTION_PROFILE)
class MMDAgentExReaction(Component):
    """Reaction of one MMDAgent-EX virtual avatar: motions played once.

    Args:
        connection: The connection to MMDAgent-EX, shared with the other components.
        model: The model alias of the virtual avatar in the content, ``0`` in the Example.
        motions: The reactions by name, in order. The first is the default.
        start_timeout: How long a start waits for MMDAgent-EX to begin the motion.
    """

    def __init__(
        self,
        connection: MMDAgentExConnection,
        model: str,
        motions: Mapping[str, Motion],
        *,
        start_timeout: float = 10.0,
    ) -> None:
        if not motions:
            raise ValueError("Reaction needs at least one motion")
        self._connection = self.uses(connection)
        self._model = model
        self._motions = dict(motions)
        self._runner = ActionRunner(connection, start_timeout)
        default = next(iter(self._motions))
        profile = type(self).rois_profile()
        profile = profile.model_copy(
            update={
                "parameter_profiles": [
                    p.model_copy(update={"default_value": default})
                    if p.name == "reaction_ref"
                    else p
                    for p in profile.parameter_profiles
                ]
            }
        )
        vars(self)["rois_profile"] = lambda: profile

    @query("available_reactions")
    async def available_reactions(self) -> dict[str, object]:
        return {"available_reactions": list(self._motions)}

    @command("set_parameter")
    async def check(self, values: Mapping[str, Any]) -> None:
        reaction = values.get("reaction_ref")
        if reaction is not None and str(reaction) not in self._motions:
            raise ValueError(f"No reaction is named {reaction!r}. See available_reactions")

    @command("start")
    async def start(self) -> None:
        name = str(self.parameters.get("reaction_ref", next(iter(self._motions))))
        motion = self._motions.get(name)
        if motion is None:
            raise CommandFailed(CompletedStatus.ERROR, f"No reaction is named {name!r}")
        file = message_field(motion.file)
        model = self._model
        await self._runner.run(
            Action(
                start=f"MOTION_ADD|{model}|{MOTION_ALIAS}|{file}|{motion.mode}|ONCE",
                started=f"MOTION_EVENT_ADD|{model}|{MOTION_ALIAS}",
                ended=f"MOTION_EVENT_DELETE|{model}|{MOTION_ALIAS}",
                halt=f"MOTION_DELETE|{model}|{MOTION_ALIAS}",
                hint=f"Is {file!r} a motion file of the content, and {model!r} its model?",
            )
        )

    @command("stop")
    async def stop(self) -> None:
        await self._runner.halt()
