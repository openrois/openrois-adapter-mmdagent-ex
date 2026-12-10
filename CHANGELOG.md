# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Connection to a running MMDAgent-EX through its Plugin_Remote TCP server, shared by
  all components. It reports ERROR while MMDAgent-EX does not answer and reconnects on
  its own.
- SystemInformation component: serves `engine_status`.
- SpeechSynthesis component: speaks `speech_text` with lip sync in a voice of the
  content, chosen by `character` or `language`, and lists them in `available_voices` and
  `synthesizable_languages`. `stop`, or a new `start`, ends the speech with ABORT.
- Reaction component: plays the motion named by `reaction_ref` once, from the motions
  set in the settings, and lists them in `available_reactions`. `stop`, or a new
  `start`, ends the motion with ABORT.
- A start whose voice or motion file the content lacks ends with ERROR after
  `connection.start_timeout`.
- `adapter.example.yaml`, with settings for the MMDAgent-EX Example content.
- The adapter's token for a gateway that authenticates, from
  `OPENROIS_ADAPTER_GATEWAY_TOKEN` (setting `gateway_token`, with no flag). The README
  shows how to create it with `openrois-gateway auth add mmdagent-ex --adapter`.

### Changed

- The adapter, now 0.2.0.dev1, requires the OpenRoIS 0.2 packages:
  `openrois-engine`, `openrois-components-core` and `openrois-interfaces` 0.2.0 or
  later, before 0.3.

### Known Issues

- On Linux, MMDAgent-EX exits when the adapter disconnects, so stopping or restarting
  the adapter stops MMDAgent-EX too. Start MMDAgent-EX again after the adapter.
- MMDAgent-EX has no volume per speech, so SpeechSynthesis accepts `volume` but does not
  apply it.
- Tried on Linux with the Example content only, not yet on Windows or macOS.
