"""OpenRoIS components for an MMDAgent-EX virtual avatar.

Canonical RoIS components that drive a virtual avatar in a running MMDAgent-EX through its
Plugin_Remote TCP server. Each one is a ``Component`` of ``openrois-components-core``:

- ``MMDAgentExSystemInformation``: the status of the engine.
- ``MMDAgentExSpeechSynthesis``: a text spoken with a voice of the content, with lip sync.
- ``MMDAgentExReaction``: a motion of the content, played once.

The components of one MMDAgent-EX share one ``MMDAgentExConnection``::

    connection = MMDAgentExConnection("127.0.0.1", 50001)
    engine = Engine("mmdagent")
    engine.add_component("speech_synthesis", MMDAgentExSpeechSynthesis(
        connection, model="0", voices={"mei_voice_normal": "ja"}))
"""

from openrois_adapter_mmdagent_ex.components.connection import (
    Listener,
    MMDAgentExConnection,
    message_field,
)
from openrois_adapter_mmdagent_ex.components.reaction import (
    MOTION_ALIAS,
    MMDAgentExReaction,
    Motion,
)
from openrois_adapter_mmdagent_ex.components.speech_synthesis import (
    DEFAULT_CHARACTER,
    MMDAgentExSpeechSynthesis,
)
from openrois_adapter_mmdagent_ex.components.system_information import MMDAgentExSystemInformation

__all__ = [
    "DEFAULT_CHARACTER",
    "MOTION_ALIAS",
    "Listener",
    "MMDAgentExConnection",
    "MMDAgentExReaction",
    "MMDAgentExSpeechSynthesis",
    "MMDAgentExSystemInformation",
    "Motion",
    "message_field",
]
