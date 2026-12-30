# OpsPilot Captions — source prototype

## Status and scope

This is a fresh, standalone Windows x64 source prototype, development version **0.1.1**. The Python UI manually selects a visible-window process candidate, starts local captions only after an explicit **Start captions**, and stops/clears with **Stop / clear**. No call app is certified yet. Candidate enumeration reads process IDs, executable basenames and creation times, not window titles or process memory.

The native backend uses Microsoft WASAPI **include-target-process-tree** loopback. Opening loopback does not confirm that the selected app has rendering streams or that its playback is reaching captions; silence alone is not an error or grounds to broaden capture. It never opens a microphone or a default endpoint and has no whole-system fallback. Scope is the selected process **and its children**, not a speaker, browser tab or individual call. All playback inside that tree can appear; a brokered renderer outside it can be missed. Silence does not establish isolation.

Capture uses 44,100 Hz stereo PCM16, downmixed in memory to mono for Vosk at the same sample rate. Native discontinuities stop the session. Captions, PCM and model state stay in process memory/pipes; there is no recording, transcript export, telemetry, automatic model download or startup registration. Stop and window-close clear displayed text. This is not a hardened privacy sandbox: Windows paging/crash dumps and third-party native internals are outside this source prototype's guarantees.

The helper executable and the entire extracted model tree must be trusted inputs. Root/ancestor reparse rejection is not a recursive model-content audit, and the Python network audit hook is not a sandbox for native dependency code. Long uninterrupted speech can retain recognizer-internal decoder state; bounded app buffers do not establish bounded total recognizer memory or sustained low latency.

## Windows prerequisites

- Windows x64 build **20348 or later** (Windows 11 is the normal desktop target); older common Windows 10 desktop builds are unsupported. Activation may still fail and must do so visibly, with no fallback.
- CPython x64 3.11+ with Tk included. Windows Python/dependency compatibility still needs native qualification.
- Visual Studio 2022 C++ build tools, CMake 3.24+, Windows SDK 10.0.20348.0 or newer. Use an x64 developer console. No application installer is supplied.
- An explicitly chosen, extracted local Vosk model. A small English option is `vosk-model-small-en-us-0.15` (Apache-2.0). Obtain it manually from the official model catalogue below, review its license, and keep it outside Git. Models/binaries are not bundled. Network/UNC/mapped network locations are rejected for model/helper inputs.

From the repository root in an x64 PowerShell developer console:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
cmake -S native -B build/native -A x64
cmake --build build/native --config Release
.\.venv\Scripts\python.exe -m call_captions.ui
```

Model installation and dependency setup can use the network; **caption processing does not**. The worker installs a Python network audit guard and only calls Vosk's explicit local-path model constructor. Vosk's optional downloader/server modules are not used. Tk UI state and captions are not persisted.

The default helper location is `build/native/Release/call-captions-capture.exe`; Browse can select the locally built file. Start a **public/synthetic speech player**, Refresh, select its actual rendering process tree, select the extracted model, and click Start. Do not use real calls for this prototype. If a browser's renderer cannot be scoped predictably, stop and use separate simple player processes; never broaden capture to make it work.

## Ownership and errors

The UI starts a dedicated recognition worker. Before granting its startup handshake, the UI assigns it to a Windows kill-on-close Job Object. Native capture is a descendant in that job. Stop terminates only this owned job, waits for zero active processes and then clears the session. It never terminates the selected playback app. If job assignment or shutdown confirmation fails, capture is not admitted or replacement Start stays blocked.

The native helper independently binds selected PID + creation FILETIME, holds that process handle, and monitors both the playback process and recognition-worker owner. Its COM completion handler is free-threaded; activation has a ten-second deadline. There is no activation retry. Native failures and unexpected process exit stop processing. Late messages from a stopped session are generation-fenced. A bounded mailbox holds at most 32 recent events and the UI retains eight final caption segments plus one partial, each capped at 1,000 characters.

## Checks (no capture)

The canonical suite requires a host C++17 compiler for the inert activation-boundary fixture: `g++` on Linux or `cl` in the Windows x64 developer console. `CXX` can select an alternative GCC-compatible compiler or MSVC executable. A missing compiler is an explicit test error, not a skipped isolation check. The MSVC fixture path itself still needs Windows qualification.

```powershell
$env:PYTHONPATH = 'src'
py -3 -m unittest discover -s tests -v
```

Portable C++ identity checks on a C++17 host:

```sh
mkdir -p build
g++ -std=c++17 -Wall -Wextra -Werror native/tests/policy_test.cpp -o build/policy-test
build/policy-test
```

These are **inert/synthetic** checks of explicit admission, duplicate Start rejection, idempotent Stop, shutdown-failure ownership, stale-event rejection, PID-reuse rejection, framing/downmix and bounded captions. The native activation fixture compiles the actual production admission statements and activation request, retaining their order, against inert API shims. It observes selected A versus distinct worker B/helper C, checks the PID and include-only mode at the `ActivateAudioInterfaceAsync` boundary, requires zero calls for rejected identities/liveness, and kills wrong-worker-target, exclude-tree and identity-guard-bypass mutants. The shims do not exercise SDK layouts, COM, real processes or audio. The separate simulated A/B stream test exercises the real Python PCM path; **neither fixture proves WASAPI isolation**. See `VERIFICATION.md` for actual host results and remaining Windows gates.

## Shortest Windows acceptance test (not executed here)

1. Build with the exact command above; retain compiler output and OS/Python versions. No remote installation or launch is part of this source task.
2. Use two separate simple player process trees and public/synthetic speech: A repeatedly says “alpha seven”; B says “bravo nine”. Select A. Confirm that opening, refreshing and selecting does not start capture.
3. Click Start once. Verify relevant rolling alpha captions. With A silent and B speaking alone, require no bravo captions; then reverse the selected source. Check audible source output as well as captions, since recognizer omission alone is not strong isolation proof. A later instrumented in-memory signal-level check is needed before a strong isolation claim.
4. Click Stop; require cleared captions, no later text and zero owned worker/native helper processes while both players remain running. Repeat Start/Stop, close during model loading/activation, and exit the selected player. Verify source exit stops instead of following a replacement PID.
5. Missing model, missing helper, inaccessible/exited PID, unsupported OS/activation and blocked Job Object assignment must show an error without microphone/system capture. Record finite results, not raw speech/transcripts. No real calls.

## Dependencies and references

Only source and a hash-locked dependency list are committed. Do not commit `.venv`, models, native executables/DLLs, audio, transcripts or build outputs. Before any binary distribution, retain upstream license/NOTICE files for the exact wheels/native libraries and selected model; source delivery is not binary-distribution clearance.

- Microsoft application-loopback documentation: https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/
- Activation API: https://learn.microsoft.com/en-us/windows/win32/api/mmdeviceapi/nf-mmdeviceapi-activateaudiointerfaceasync
- Activation parameters: https://learn.microsoft.com/en-us/windows/win32/api/audioclientactivationparams/ns-audioclientactivationparams-audioclient_activation_params
- Vosk installation/API examples: https://alphacephei.com/vosk/install
- Vosk model catalogue and per-model licenses: https://alphacephei.com/vosk/models
- Vosk API upstream license (Apache-2.0): https://github.com/alphacep/vosk-api/blob/master/COPYING

Vosk 0.3.45 is the sole direct runtime dependency. Its locked transitive packages include CFFI, pycparser, requests, urllib3, idna, certifi, charset-normalizer, srt, tqdm, websockets and Windows-only colorama. Those libraries are redistributable under their respective upstream licenses; no third-party binaries or model files are in this repository. Requests/websockets arrive as Vosk dependencies, not runtime network features of this app.
