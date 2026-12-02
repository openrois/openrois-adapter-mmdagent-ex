"""SystemInformation for MMDAgent-EX.

``engine_status`` reports the status of the engine that hosts the component, and when
the component connected. A virtual avatar has no place in a room, so the component
does not serve ``robot_position``. While MMDAgent-EX is not connected, this component
reports ERROR like the others, and the engine refuses its queries.
"""

from __future__ import annotations

from datetime import UTC, datetime

from openrois.components.core import Component, component, query
from openrois.interfaces.components import SYSTEM_INFORMATION_PROFILE

from openrois_adapter_mmdagent_ex.components.connection import MMDAgentExConnection


@component(SYSTEM_INFORMATION_PROFILE)
class MMDAgentExSystemInformation(Component):
    """SystemInformation of one MMDAgent-EX.

    Args:
        connection: The connection to MMDAgent-EX, shared with the other components.
    """

    def __init__(self, connection: MMDAgentExConnection) -> None:
        self._connection = self.uses(connection)
        self._started = datetime.now(UTC)

    async def connect(self) -> None:
        self._started = datetime.now(UTC)

    @query("engine_status")
    async def engine_status(self) -> dict[str, object]:
        """The status of the engine, and when the component connected."""
        return {"operable_time": self._started, "status": self.engine_state()}
