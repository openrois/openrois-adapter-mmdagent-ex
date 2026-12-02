"""SpeechSynthesis for an MMDAgent-EX virtual avatar.

``start`` speaks ``speech_text`` with the voice ``character`` and ends when the voice
ends: it sends ``SYNTH_START|<model>|<voice>|<text>`` and completes OK on
``SYNTH_EVENT_STOP|<model>``. The virtual avatar moves its lips to the voice, as MMDAgent-EX
does for every speech. ``ssml_text`` is spoken as its plain text when ``speech_text`` is
empty. ``stop``, or a new ``start``, cuts the voice off with ``SYNTH_STOP|<model>``, and
the start ends with ABORT.

The voices are the voice names of the content, defined in its .ojt file for Open JTalk
(Japanese, such as ``mei_voice_normal``) and its .fph file for FLite+HTS_Engine
(English, such as ``slt_voice_normal``). The adapter cannot ask MMDAgent-EX for them, so
they come from the settings, each with its language. ``character`` ``default`` is the
first voice of ``language``. ``volume`` is stored but not applied: MMDAgent-EX has no
volume per speech.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from openrois.components.core import CommandFailed, Component, command, component, query
from openrois.interfaces.components import SPEECH_SYNTHESIS_PROFILE
from openrois.interfaces.profiles import HRIComponentProfile
from openrois.interfaces.service import CompletedStatus

from openrois_adapter_mmdagent_ex.components._command import Action, ActionRunner
from openrois_adapter_mmdagent_ex.components.connection import MMDAgentExConnection, message_field

#: The ``character`` value that stands for the first voice of the language.
DEFAULT_CHARACTER = "default"


def _with_defaults(profile: HRIComponentProfile, **defaults: str) -> HRIComponentProfile:
    return profile.model_copy(
        update={
            "parameter_profiles": [
                p.model_copy(update={"default_value": defaults[p.name]})
                if p.name in defaults
                else p
                for p in profile.parameter_profiles
            ]
        }
    )


@component(SPEECH_SYNTHESIS_PROFILE)
class MMDAgentExSpeechSynthesis(Component):
    """SpeechSynthesis of one MMDAgent-EX virtual avatar, with lip sync.

    Args:
        connection: The connection to MMDAgent-EX, shared with the other components.
        model: The model alias of the virtual avatar in the content, ``0`` in the Example.
        voices: The voice names of the content, each with its ISO 639-1 language, in
            order of preference.
        start_timeout: How long a start waits for MMDAgent-EX to begin speaking.
    """

    def __init__(
        self,
        connection: MMDAgentExConnection,
        model: str,
        voices: Mapping[str, str],
        *,
        start_timeout: float = 10.0,
    ) -> None:
        if not voices:
            raise ValueError("SpeechSynthesis needs at least one voice")
        self._connection = self.uses(connection)
        self._model = model
        self._voices = dict(voices)
        self._runner = ActionRunner(connection, start_timeout)
        # The engine reads the profile from the component, so this instance serves the
        # language of its first voice as the default.
        first_language = next(iter(self._voices.values()))
        profile = _with_defaults(type(self).rois_profile(), language=first_language)
        vars(self)["rois_profile"] = lambda: profile

    @query("synthesizable_languages")
    async def synthesizable_languages(self) -> dict[str, object]:
        return {"languages": sorted(set(self._voices.values()))}

    @query("available_voices")
    async def available_voices(self) -> dict[str, object]:
        return {"characters": list(self._voices)}

    @command("set_parameter")
    async def check(self, values: Mapping[str, Any]) -> None:
        language = values.get("language")
        if language is not None and language not in self._voices.values():
            raise ValueError(f"No voice speaks {language!r}. See synthesizable_languages")
        character = values.get("character")
        if character is not None and character not in (DEFAULT_CHARACTER, *self._voices):
            raise ValueError(f"No voice is named {character!r}. See available_voices")

    @command("start")
    async def start(self) -> None:
        text = self._text()
        if not text:
            raise CommandFailed(CompletedStatus.ERROR, "speech_text is empty")
        voice = self._voice()
        await self._runner.run(
            Action(
                start=f'SYNTH_START|{self._model}|{voice}|"{text}"',
                started=f"SYNTH_EVENT_START|{self._model}",
                ended=f"SYNTH_EVENT_STOP|{self._model}",
                halt=f"SYNTH_STOP|{self._model}",
                hint=f"Is {voice!r} a voice of the content, and {self._model!r} its model?",
            )
        )

    @command("stop")
    async def stop(self) -> None:
        await self._runner.halt()

    def _voice(self) -> str:
        character = str(self.parameters.get("character", DEFAULT_CHARACTER))
        if character != DEFAULT_CHARACTER:
            return character
        language = self.parameters.get("language")
        for voice, voice_language in self._voices.items():
            if voice_language == language:
                return voice
        return next(iter(self._voices))

    def _text(self) -> str:
        """The text to speak, in one message field: speech_text, or ssml_text's text."""
        text = str(self.parameters.get("speech_text", ""))
        if not text.strip():
            text = re.sub(r"<[^>]*>", " ", str(self.parameters.get("ssml_text", "")))
        # The text goes in double quotes, so that MMDAgent-EX keeps its spaces.
        return message_field(text).replace('"', "'")
