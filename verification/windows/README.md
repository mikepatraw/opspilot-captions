# Single-attempt hosted Windows synthetic acceptance

Application source: **d0802430b420b14c7cf197946dd0429c059eecfb (0.1.1)**.
Only this additive verification directory and branch-only workflow differ. Native and Python application source, version, requirements lock, public main and previous compile branch remain untouched.

## Released scope and invocation

One push to `verify/windows-synthetic-d080243` starts one `windows-2022` x64 job, with `contents: read`, no secrets, upload, release, installer or charged runner selection. There is no manual trigger, rerun, cancellation, repush, or user-machine route. `run.ps1` rejects run attempts other than 1. Operator must not push another commit to the retained branch. A queued job is observed read-only; it is not replaced.

The job checks out application and verification inputs separately. It compiles the original native target through its unchanged CMakeLists, plus a test-only preflight/renderer. CMake 3.27+'s documented `-A 'x64,version=10.0.26100.0'` pins the SDK; both resolved CMake metadata and the actual generated capture project must agree before build. Resolved tool/compiler/SDK paths and both executable SHA256/size are printed **before execution**. No binaries leave the runner.

**First runtime operation:** `synthetic-fixture.exe preflight`. It only queries the process session, WTS connection state, visible window-station/input-desktop access, active render endpoint count and default console render endpoint availability. It never initializes an audio client. A nonzero session, WTSActive, visible station, accessible input desktop, active render endpoint and default render endpoint are all required. This is eligibility, not proof of working playback.

Failure is terminal (exit78), with exact finite native preflight JSON and every downstream acceptance gate **NOTRUN**. No services, drivers, devices, policies, sessions or scheduled tasks are changed. No capture/render, dependency/model installation or Tk launch follows a failed preflight. This blocked path is an expected possible outcome, **not acceptance PASS**.

## Conditional full acceptance, only after preflight PASS

1. Install the original hash-locked dependencies into a fresh runner-local venv. Explicitly prepare the official Apache-2.0 `vosk-model-small-en-us-0.15` archive, SHA256 `30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498` (observed download from the official catalogue; not an upstream signed checksum). Bound archive size/membership/expansion before extraction. No weights/binaries enter Git or an uploaded artifact.
2. Start two distinct, owned, visible renderer processes A/B. They use in-process Windows SAPI for the authored synthetic phrases “alpha seven”/“bravo nine” and waveOut for diagnostic markers 997Hz/1511Hz, PCM16 stereo44100Hz, amplitude6000. Silent streaming continues when a marker is off, so an unselected-only test requires actual zero-valued **captured samples**, not absent packets or absent text. No microphone or system-loopback capture API is present in the fixture.
3. Explicit native probe admissions: select A, then B, using the same exact-source helper. Each selection tests selected-only, unselected-only and both-marker phases. Each measured phase lasts3s after a0.5s transition exclusion. Require2.7–3.3s of captured frames, receipt gaps<=0.25s and edge coverage<=0.25s. Selected tone amplitude>=0.01; unselected tone<=max(0.0005,1% selected amplitude). In an unselected-only phase **all observed RMS<=0.0005**. The aggregate oracle rejects no samples, insufficient coverage, wrong-selected and mixed-marker controls. Times are receipt times, not hardware timestamps; finite buffered-pipe/backlog uncertainty remains. Transition exclusion and sample/time coverage are the bounded mitigation, not a sample-accurate timestamp claim.
4. Construct the actual production Tk App. Real visible-source enumeration must include both owned renderers. Refresh, select and enter input paths without Start: require zero Worker constructions, no session ownership, and no descendants except the two players. The measuring Worker subclass only records construction then delegates every operation to the unchanged real Worker; it is not a fake capture or recognizer.
5. Actual Start on A, await real production readiness (35s maximum), speak A and inspect relevant widget content in memory (12s maximum); retain boolean only. Invoke real Stop button and require cleared text/buffer, cleared ownership, closed production Job, stopped reader, signaled retained worker/helper handles and unchanged live players. Inject old-generation partial/final/status/error/ended events and require unchanged empty text/status. This is a deliberately injected late-event **UI fence** check, not proof of an observed native timing race.
6. Actual Start on B, relevant speech check, then invoke the registered WM_DELETE_WINDOW callback. Require root widget destruction, cleared caption buffer, closed worker/helper handles/Job/thread and zero residual owned descendants except players. Finally retire the two synthetic renderers and require zero owned descendants overall.

Native PCM isolation and real production caption/Stop/close are separate cohorts and separately reported. A shim result cannot pass WASAPI isolation; a transcript omission cannot pass isolation. Active Stop/active Close do not qualify close-during-model-load or activation-pending shutdown. Any actual failure stops new test admissions; remaining activity is owned cleanup only. Constructor cleanup, Job-failure cleanup and diagnostic allowlisting have inert tests. Cleanup failure keeps the overall result FAIL; it is never promoted into successful production Stop.

Captured PCM, recognized text and widget contents exist in bounded RAM/pipes only. Retained output is source/model/input identity, aggregate signal metrics and finite gate/status/reason/class/cleanup observations. The local model and synthetic inputs are not captured customer audio. No screenshots, raw PCM/transcript artifacts, private data, provider calls or Anthropic fallback.

## Local checks and limits

`PYTHONPATH=src python -m unittest discover -s verification/windows -p 'test_*.py' -v`

Run the existing source-bound unit suite and synthetic Tk smoke separately; those are not native acceptance. Windows-only ctypes/private CPython handle attributes are exercised only on the admitted Windows runner. Native MSVC compilation and Windows runtime results must come from the single hosted job, never inferred from static review.

## Ready bounded next proposal if hosted audio is unavailable

Preserve the exact run URL, workflow/application SHA, selected SDK/compiler, helper digest/size, preflight JSON, effect counts and all NOTRUN gates. Do **not** retry or repair the hosted environment. Ask PA to decide whether to authorize a **new separately bounded interactive disposable Windows x64 lab** with an existing functioning render endpoint and a provenance-bound local model; not Mike's machine, not a service/session bypass, and no paid setup without explicit approval. Reuse this reviewed protocol and exact source pin; fresh platform/identity/model/helper guards are required. Proposed budget: one build/preflight, two owned synthetic sources, reciprocal three-phase native PCM measurements, one active Stop and one active window Close, <=5min runtime, no raw capture/text retention, no retries. That proposal is not execution permission or an alternate executor for this attempt.

## Primary references consulted

- CMake `CMAKE_GENERATOR_PLATFORM`, `version=` SDK selection (introduced3.27): https://cmake.org/cmake/help/latest/variable/CMAKE_GENERATOR_PLATFORM.html
- Official Windows2022 runner image inventory (CMake3.31.6, SDK26100 listed at authoring): https://github.com/actions/runner-images/blob/main/images/windows/Windows2022-Readme.md
- Microsoft WTSQuerySessionInformationW and MMDevice endpoint enumeration: https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/nf-wtsapi32-wtsquerysessioninformationw and https://learn.microsoft.com/en-us/windows/win32/api/mmdeviceapi/nf-mmdeviceapi-immdeviceenumerator-enumaudioendpoints
- Official model catalogue and license: https://alphacephei.com/vosk/models

Live inventory is not a pin for a future image; the job retains its actual ImageOS/ImageVersion and fails if the approved SDK is unavailable.
