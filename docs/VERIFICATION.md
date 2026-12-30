# OpsPilot Captions — prototype verification

## Current 0.1.1 review correction

Tested locally on Linux x86_64 on December 30, 2026. **Windows build/capture, process isolation and call-app compatibility remain unverified.**

- Canonical `PYTHONPATH=src python3 -m unittest discover -s tests -v`: **22 tests / OK**, including four new production-bound activation tests and one status regression. Real Tk synthetic Start/Stop/status/rolling-text/clear/late-event smoke and Python syntax checks also pass.
- The inert C++ fixture compiles the actual `capture.cpp` admission and activation statements against fake OS APIs. Selected PID **101** (A), unselected recognition-worker PID **202** (B) and helper PID **303** (C) are distinct. The actual activation-call shim observes A and include-only mode; **nine rejected-source cases make zero activations**. Wrong-worker-target, exclude-tree and identity-guard-bypass mutants compile and fail the behavioral oracle. No real process, device, Windows SDK or COM is exercised. Native capture/policy source is unchanged.
- UI candidate wording now explicitly says playback compatibility is unverified. After the native header, status says loopback opened and playback is unverified. A valid header without PCM returns normally without recognition; the UI can remain active without text. No silence-triggered error or broader capture path was added. Both wording checks failed before correction and passed afterward.
- `uv build --wheel --out-dir dist`: **built `call_captions-0.1.1-py3-none-any.whl`**. ZIP integrity and RECORD hashes pass; embedded METADATA is `Name: call-captions`, `Version: 0.1.1`. All eight packaged Python sources match the working source. This remains a frontend-only wheel without a native helper/model, not a Windows distribution.
- Integrated-source scan: **25 publishable files, zero prohibited-reference/secret/unsafe-execution findings, no bundled binaries**. Dependency lock unchanged; it contains external dependency pins, not an application-version field.
- The public-main checkpoint fetched during integration and the original prototype commit are preserved as ancestors on **local main**, without local reset/rebase/history rewriting. This is not a claim that the latest public lineage is integrated; public-lineage reconciliation remains separate before any publication. The cleaned README is retained and extended with actual 0.1.1/0.1.0 changes. New commits use the project owner's author and committer identity, with no co-author trailers. Nothing is pushed, tagged or released.

The initial fixture run exposed an unused-shim compile warning in the guard-bypass mutation. That was a harness failure, not a killed behavioral mutation; it is retained separately. The corrected mutant still evaluates the shim but bypasses only the identity predicate, then fails because a rejected source reaches activation.

Raw local receipts are retained in the ignored `.verification/rework-*` files, including RED wording checks, the original harness failure, corrected activation/mutation checks, integrated-main tests/UI, wheel build, metadata and source scan. Initial 0.1.0 results below are historical, not fresh 0.1.1 runs. PA acceptance remains separate from these implementer checks.

## Historical 0.1.0 observations

Tested locally on Linux x86_64 on December 30, 2026. **This is not a verified Windows application build or a call-app compatibility claim.**

| Check | Actual result | Evidence boundary |
|---|---|---|
| `PYTHONPATH=src python3 -m unittest discover -s tests -v` | `Ran 17 tests` / `OK` | Synthetic logic, static native include-only assertion, and actual Linux unsupported-platform CLI exits. Independently rerun by a read-only reviewer: 17 PASS. |
| `g++ -std=c++17 -Wall -Wextra -Werror native/tests/policy_test.cpp -o build/policy-test` then `build/policy-test` | `PASS: 6 identity cases + include-only constant (synthetic, not WASAPI proof)` | Portable identity helper only, not Windows capture compilation. |
| `DISPLAY=:92 PYTHONPATH=src python3 tools/ui_smoke.py` under Xvfb | `PASS: real Tk widgets, manual Start/Stop, rolling text, clear and late-event fence (synthetic backend)` | Actual Tk interaction with a fake capture/recognition worker; no device access. |
| `uv build --wheel --out-dir dist` | `Successfully built dist/call_captions-0.1.0-py3-none-any.whl` | Python frontend package builds. The wheel does not contain the native helper or a model and is not a complete Windows app distribution. |
| `python3 -m compileall -q src tests tools` | exit 0 | Python syntax only. |
| `git diff --cached --check` | exit 0 | Staged whitespace check. |
| `.venv/bin/python tools/model_smoke.py models/vosk-model-small-en-us-0.15` | `PASS: real local Vosk model, 44100 Hz downmixed PCM, two seconds synthetic silence, no hallucinated text` | Actual Vosk 0.3.45 native library and model, in-memory silence only. Not speech accuracy, latency, Windows capture or source-isolation evidence. |

The local optional smoke model was downloaded from the official Vosk model catalogue into the Git-ignored `models/` directory. No model or binary is staged. No audio/transcript file was produced. Dependency installation was hash-locked; the runtime worker does not download models.

## Exact Windows boundary

The host is Linux and has no Windows SDK/runtime. The attempted local native compilation:

```text
g++ -std=c++17 -Wall -Wextra -Werror native/capture.cpp -o build/native-unavailable
native/capture.cpp:2:10: fatal error: windows.h: No such file or directory
compilation terminated.
```

Exit: **1**. This is a platform/toolchain boundary, not a successful native build. No remote Windows target was installed or launched. No WASAPI activation, process isolation, microphone/device operation or real call was tested.

## Review and open gates

At the initial 0.1.0 checkpoint, an independent read-only internal reviewer inspected all 21 then-staged implementation/test/build/documentation files, read five raw check receipts and independently reran the 17-test suite. Its verdict was **source-review PASS**, not Windows/runtime acceptance. PA subsequently demonstrated that those isolation checks missed a wrong-target mutation and requested production-bound activation coverage plus a UI compatibility correction. The 0.1.1 changes above address those findings; the initial verdict is not acceptance of the corrected revision.

Remaining Windows gates:

- MSVC/SDK compile/link and actual ctypes/COM/Job Object execution.
- Native activation and first-packet/discontinuity behavior; Stop and window-close must prove zero worker/helper orphans, including during model loading/activation.
- Two independent public/synthetic speech players must establish process-tree isolation. The synthetic A/B PCM check does not exercise Windows routing.
- Actual speech relevance, rolling-caption latency, sustained-memory/backpressure behavior, renderer topology and candidate-app compatibility.
- Native helper failures currently surface a finite phase/exit message; richer sanitized stage diagnostics and direct Worker/Job fault-injection coverage remain useful follow-ups.

**Shortest next test:** on an explicitly admitted local Windows x64 test host, run the documented CMake build, then the two-player public/synthetic-speech Start/Stop/isolation procedure in `PROTOTYPE.md`. Do not begin with real calls and do not broaden capture when a source fails.

## Delivery boundary

Local-main source checkpoint only. No push, pull request, tag, release, CI/policy/ACL change, remote target operation or installed-app modification. Display name is **OpsPilot Captions**. The public README cleanup/history is preserved; its current status and per-version changes were updated locally under the latest direction. Repository metadata is unchanged.
