"""The adapter command: its settings, the engine it builds, and the example settings."""

from __future__ import annotations

from pathlib import Path

import pytest
from openrois.engine.config import ConfigError

from openrois_adapter_mmdagent_ex import MMDAgentExConfig, build_engine, cli, load_config
from openrois_adapter_mmdagent_ex.components import (
    MMDAgentExReaction,
    MMDAgentExSpeechSynthesis,
    MMDAgentExSystemInformation,
)

ROOT = Path(__file__).parent.parent


def load(tmp_path: Path, yaml_text: str | None = None, *argv: str, **env: str) -> MMDAgentExConfig:
    args = list(argv)
    if yaml_text is not None:
        path = tmp_path / "adapter.yaml"
        path.write_text(yaml_text, encoding="utf-8")
        args = ["--config", str(path), *args]
    return load_config(args, env)


def test_the_defaults_fit_the_example_content(tmp_path: Path) -> None:
    config = load(tmp_path)
    assert config.engine_id == "mmdagent-ex"
    assert config.host_and_port() == ("127.0.0.1", 50001)
    assert config.model == "0"
    assert next(iter(config.speech_synthesis.voices)) == "mei_voice_normal"
    assert list(config.reaction.motions) == ["bow", "smile"]


def test_the_example_settings_load_as_they_are() -> None:
    config = load_config(["--config", str(ROOT / "adapter.example.yaml")], {})
    assert config == MMDAgentExConfig()


def test_the_address_comes_from_the_flags_or_the_environment(tmp_path: Path) -> None:
    config = load(tmp_path, None, OPENROIS_ADAPTER_ROBOT_ADDRESS="192.168.1.20:50002")
    assert config.host_and_port() == ("192.168.1.20", 50002)
    config = load(tmp_path, None, "--robot-address", "mmd.local:6000")
    assert config.host_and_port() == ("mmd.local", 6000)


def test_the_token_comes_from_the_environment_and_has_no_flag(tmp_path: Path) -> None:
    config = load(tmp_path, None, OPENROIS_ADAPTER_GATEWAY_TOKEN="secret")
    assert config.gateway_token == "secret"
    assert load(tmp_path).gateway_token is None
    with pytest.raises(SystemExit):
        load(tmp_path, None, "--gateway-token", "secret")


def test_the_gateway_connection_carries_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    served: list[tuple[str, str | None]] = []

    class Client:
        def __init__(self, engine: object, url: str, *, token: str | None = None) -> None:
            served.append((url, token))

        def run(self) -> None:
            pass

    monkeypatch.delenv("OPENROIS_ADAPTER_GATEWAY_TOKEN", raising=False)
    monkeypatch.setattr(cli, "WsClient", Client)
    path = tmp_path / "adapter.yaml"
    path.write_text("gateway_token: from-the-file\n", encoding="utf-8")
    cli.main(["--config", str(path)])
    assert served == [("ws://127.0.0.1:8765", "from-the-file")]


def test_invalid_settings_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="robot_address"):
        load(tmp_path, "robot_address: localhost\n")
    with pytest.raises(ConfigError, match="model"):
        load(tmp_path, "model: 'a|b'\n")
    with pytest.raises(ConfigError, match="speech_synthesis.voices"):
        load(tmp_path, "speech_synthesis:\n  voices: {}\n")
    with pytest.raises(ConfigError, match="reaction.motions"):
        load(tmp_path, "reaction:\n  motions:\n    bow:\n      file: a.vmd\n      mode: HALF\n")
    with pytest.raises(ConfigError, match="dance"):
        load(tmp_path, "dance: true\n")


def test_the_engine_serves_the_three_components(tmp_path: Path) -> None:
    engine = build_engine(load(tmp_path))
    assert engine.engine_id == "mmdagent-ex"
    assert [type(c) for c in engine.local_components()] == [
        MMDAgentExSystemInformation,
        MMDAgentExSpeechSynthesis,
        MMDAgentExReaction,
    ]
