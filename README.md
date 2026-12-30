# OpsPilot Captions

A standalone Windows app in development for reading what the other person says on a call when the room around you is loud.

## First milestone

- Select a supported call app and start or stop captions with one click.
- Capture the call app's digital playback, never the microphone. If app-scoped capture is unavailable, show why rather than silently switching to all system audio.
- Show a rolling, readable transcript.
- Aim for on-device speech recognition, with no audio recording, saved transcript, or telemetry by default.

App-scoped capture isolates playback by application, not by speaker. Anything the call app itself plays, including other participants, its alert sounds, or voice returned through echo, may still appear in the captions.

## Status

First development version: `0.1.0`. No downloadable Windows build or tested call-app compatibility yet.

## Versioning

The package version is set in `pyproject.toml` in the application source. Use `MAJOR.MINOR.PATCH`: major for breaking changes, minor for features, and patch for fixes. Release tags use `vMAJOR.MINOR.PATCH` and must match the package version and the exact commit used to build the release. A development version is not a release.
