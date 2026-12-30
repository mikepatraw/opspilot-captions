# Call Captions

A standalone Windows app in development for reading what the other person says on a call when the room around you is loud.

## First milestone

- Select a supported call app and start or stop captions with one click.
- Capture the call app's digital playback, never the microphone. If app-scoped capture is unavailable, show why rather than silently switching to all system audio.
- Show a rolling, readable transcript. No generated answers, suggestions, summaries, or screen capture.
- Aim for on-device speech recognition, with no audio recording, saved transcript, or telemetry by default.

App-scoped capture isolates playback by application, not by speaker. Anything the call app itself plays, including other participants, its alert sounds, or voice returned through echo, may still appear in the captions.

## Status

Project kickoff. No downloadable build or tested call-app compatibility yet.
