# OpenRoIS Adapter for MMDAgent-EX

The [OpenRoIS](https://openrois.org) adapter for [MMDAgent-EX](https://mmdagent-ex.dev/).
It serves canonical RoIS components for a virtual avatar in a running MMDAgent-EX, so that
a service application makes the virtual avatar speak and react through an OpenRoIS gateway
with the standard RoIS interfaces, as it would a physical robot.

> [!WARNING]
> The adapter is in very early development (0.2.0.dev1, pre-alpha). The settings, the
> behaviour and the API may change at any time before 0.2.0.

[![CI](https://github.com/openrois/openrois-adapter-mmdagent-ex/actions/workflows/ci.yml/badge.svg)](https://github.com/openrois/openrois-adapter-mmdagent-ex/actions/workflows/ci.yml)
[![OMG RoIS 2.0](https://img.shields.io/badge/OMG%20RoIS-2.0-0070C0)](https://www.omg.org/spec/RoIS/2.0)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-2E5C8A)](LICENSE)

## Installation

### Prerequisites

- [MMDAgent-EX](https://mmdagent-ex.dev/docs/build/), on Windows, macOS or Linux, with a
  content such as the [Example content](https://github.com/mmdagent-ex/example).
- Python 3.12 or later.
- An [OpenRoIS gateway](https://pypi.org/project/openrois-gateway/). The adapter runs
  on the OpenRoIS 0.2 packages (`openrois-engine`, `openrois-components-core` and
  `openrois-interfaces` 0.2.0 or later, before 0.3).

### Install the Adapter

From a clone of this repository, in a virtual environment:

```bash
pip install -e . openrois-gateway
```

### Prepare the Content

The adapter talks to MMDAgent-EX through
[Plugin_Remote](https://mmdagent-ex.dev/docs/remote-tcpip/) over TCP. Turn it on in the
content's `.mdf`:

```
Plugin_Remote_EnableServer=true
Plugin_Remote_ListenPort=50001
```

## Usage

> [!CAUTION]
> On Linux, MMDAgent-EX currently exits when any Plugin_Remote client disconnects, so
> stopping or restarting the adapter stops MMDAgent-EX too. Start MMDAgent-EX again after
> the adapter.

Copy [`adapter.example.yaml`](adapter.example.yaml) to `adapter.yaml` and edit it for your
content. Then start the gateway, MMDAgent-EX with your content, and the adapter, in any
order:

```bash
openrois-gateway
openrois-adapter-mmdagent-ex --config adapter.yaml
```

A service application, or the
[OpenRoIS Inspector](https://github.com/openrois/openrois/tree/main/apps/inspector),
then reaches the virtual avatar through the gateway at `ws://127.0.0.1:8765`.

### Gateway With Authentication

A gateway started with an auth file accepts only the adapters that bring a token. Create
the adapter's token on the gateway for the adapter's engine id, `mmdagent-ex` by default,
since a token serves only the engine ids it lists:

```bash
openrois-gateway auth add mmdagent-ex --adapter --engine-id mmdagent-ex
```

The command prints the token once. Give it to the adapter in the environment:

```bash
OPENROIS_ADAPTER_GATEWAY_TOKEN=<token> openrois-adapter-mmdagent-ex --config adapter.yaml
```

With another `engine_id`, name it in `--engine-id` instead, once for each engine id the
adapter serves. There is no flag for the token, which would show it in the process list,
and a token in `adapter.yaml` ends up wherever the file goes. A gateway without an auth
file, the default, needs no token.

### How It Talks to MMDAgent-EX

The adapter sends [messages](https://mmdagent-ex.dev/docs/messages/) such as
`SYNTH_START` and `MOTION_ADD` to MMDAgent-EX and waits for the events that answer them.
The three components share one connection, report ERROR while MMDAgent-EX does not
answer, and reconnect on their own.

> [!IMPORTANT]
> Keep the content's `.fst` free of dialogue logic that speaks on its own, or it competes
> with the OpenRoIS application for the virtual avatar.

### Components

The adapter serves one virtual avatar under its engine id, `mmdagent-ex` by default.

| Component | Ref | In MMDAgent-EX |
|-----------|-----|----------------|
| SystemInformation | `mmdagent-ex/system_information` | `engine_status` |
| SpeechSynthesis | `mmdagent-ex/speech_synthesis` | `start` speaks `speech_text` with the voice `character`, with lip sync, until the speech ends. `language` picks the first voice of a language. `available_voices` and `synthesizable_languages` list the voices of the settings |
| Reaction | `mmdagent-ex/reaction` | `start` plays the motion named by `reaction_ref` once, until it ends. `available_reactions` lists the motions of the settings |

SpeechSynthesis and Reaction are actuation components: one application binds each at a
time. `stop`, or a new `start`, cuts the speech or the motion off, and the start ends
with ABORT. A voice or a motion file that the content does not have gets no answer from
MMDAgent-EX, so that start ends with ERROR after `connection.start_timeout` seconds.

> [!NOTE]
> MMDAgent-EX has no volume per speech, so SpeechSynthesis stores `volume` but does not
> apply it. A virtual avatar has no place in a room, so SystemInformation does not serve
> `robot_position`. An application builds its interface from the profile, which lists
> only what is served.

### Configuration

The settings come from a YAML file named by `--config` or `OPENROIS_ADAPTER_CONFIG`.
[`adapter.example.yaml`](adapter.example.yaml) holds every setting, with values that fit
the Example content: copy it to `adapter.yaml`, which git ignores. The
`OPENROIS_ADAPTER_*` environment variables and the flags `--gateway-url`, `--engine-id`,
`--robot-address` and `--log-level` override the four common settings. The token for a
gateway that authenticates comes from the environment only.

| Setting | Default | Meaning |
|---------|---------|---------|
| `gateway_url` | `ws://127.0.0.1:8765` | The gateway to connect to |
| `gateway_token` | None | The adapter's token, for a gateway with an auth file. Set it in `OPENROIS_ADAPTER_GATEWAY_TOKEN`, with no flag, rather than in the file |
| `engine_id` | `mmdagent-ex` | The first part of every component ref |
| `robot_address` | `127.0.0.1:50001` | Where MMDAgent-EX's Plugin_Remote listens, `host:port` |
| `log_level` | `info` | `debug` logs every message to and from MMDAgent-EX |
| `model` | `0` | The model alias of the virtual avatar in the content's `.fst` |
| `connection.retry` | `3.0` | Seconds between two attempts to reach MMDAgent-EX |
| `connection.start_timeout` | `10.0` | Seconds a start waits for MMDAgent-EX to begin |
| `speech_synthesis.voices` | the Example's `mei_voice_*` and `slt_voice_*` | Voice names of the content (`.ojt`, `.fph`), each with its language |
| `reaction.motions` | `bow`, `smile` | Reactions by name: a `file` relative to the content, and `mode` `PART` or `FULL` |

## Support

Report a bug or ask a question in the
[issues](https://github.com/openrois/openrois-adapter-mmdagent-ex/issues). For OpenRoIS
itself, see [openrois.org](https://openrois.org).

## Roadmap

- A fix upstream for the disconnect crash of Plugin_Remote on Linux.
- A first alpha, 0.2.0a1, on PyPI.
- More RoIS components for a virtual avatar, such as gestures and facial expressions.

## Contributing

Contributions are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers the license of
contributions, the checks to run and the tests against a real MMDAgent-EX.

## License

Copyright 2026 Coarobo GK and the OpenRoIS Community. Licensed under the
[Apache License, Version 2.0](LICENSE); the attribution is in [NOTICE](NOTICE).

## Project Status

Pre-alpha. The components pass their tests against a real MMDAgent-EX with the Example
content on Linux; Windows and macOS are not tried yet. That run confirmed how MMDAgent-EX
answers speeches and motions, including that a voice or a motion file the content lacks
gets no answer at all.

Still to check: that an English text in double quotes keeps its spaces when spoken, and
that MMDAgent-EX keeps serving the adapter after another Plugin_Remote client leaves.
