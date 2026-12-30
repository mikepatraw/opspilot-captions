# OpsPilot Captions

A standalone Windows app in development for reading what the other person says on a call when the room around you is loud.

## First milestone

- Select a supported call app and start or stop captions with one click.
- Capture the call app's digital playback, never the microphone. If app-scoped capture is unavailable, show why rather than silently switching to all system audio.
- Show a rolling, readable transcript.
- Aim for on-device speech recognition, with no audio recording, saved transcript, or telemetry by default.

App-scoped capture isolates playback by application, not by speaker. Anything the call app itself plays, including other participants, its alert sounds, or voice returned through echo, may still appear in the captions.

## Status

Current development version: `0.1.1`. The source prototype has local synthetic checks and a Python frontend wheel; Windows build/capture and call-app compatibility remain unverified. The wheel excludes the native helper and speech model and is not a complete Windows distribution.

Build instructions and scope: [prototype guide](docs/PROTOTYPE.md). Actual checks and remaining gates: [verification report](docs/VERIFICATION.md).

## Version history

### 0.1.1 — activation-boundary regression coverage and status corrections

- Exercise the production selected-process admission and activation request with inert API shims, checking selected PID, include-only mode and zero activations for rejected sources.
- Demonstrate that wrong-worker-target, exclude-tree and identity-guard-bypass mutations fail those checks.
- Correct candidate/status wording: an opened process-tree loopback does not establish app compatibility or confirm playback is reaching captions. No text alone does not trigger a capture fallback.
- Set package metadata to `0.1.1` and verify the built frontend wheel matches. These checks do not certify native Windows capture or isolation.

### 0.1.0 — initial local source prototype

- Add manual process-candidate selection, explicit Start/Stop and a bounded rolling transcript UI.
- Add Windows include-process-tree loopback helper source, local Vosk recognition and owned worker/helper shutdown logic, with no microphone or whole-system fallback.
- Add synthetic lifecycle/PCM checks, an inert identity-policy check and documented public/synthetic Windows acceptance steps. Native Windows compilation and capture were not verified.

## Versioning

The package version is set in `pyproject.toml` in the application source. Use `MAJOR.MINOR.PATCH`: major for breaking changes, minor for features, and patch for fixes. Release tags use `vMAJOR.MINOR.PATCH` and must match the package version and the exact commit used to build the release. A development version is not a release.
