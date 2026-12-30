# OpsPilot Captions — prototype verification

## Observed results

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

An independent read-only internal reviewer inspected all 21 staged implementation/test/build/documentation files, read the five raw check receipts and independently reran the 17-test suite. Its verdict was **source-review PASS**, with no confirmed blocking source defect. That verdict is static/synthetic acceptance only; PA's review is separate. This report and the trusted-input caveat were added afterward; production source is unchanged from the reviewed revision.

Remaining Windows gates:

- MSVC/SDK compile/link and actual ctypes/COM/Job Object execution.
- Native activation and first-packet/discontinuity behavior; Stop and window-close must prove zero worker/helper orphans, including during model loading/activation.
- Two independent public/synthetic speech players must establish process-tree isolation. The synthetic A/B PCM check does not exercise Windows routing.
- Actual speech relevance, rolling-caption latency, sustained-memory/backpressure behavior, renderer topology and candidate-app compatibility.
- Native helper failures currently surface a finite phase/exit message; richer sanitized stage diagnostics and direct Worker/Job fault-injection coverage remain useful follow-ups.

**Shortest next test:** on an explicitly admitted local Windows x64 test host, run the documented CMake build, then the two-player public/synthetic-speech Start/Stop/isolation procedure in `PROTOTYPE.md`. Do not begin with real calls and do not broaden capture when a source fails.

## Delivery boundary

Local feature-branch source checkpoint only. No push, pull request, tag, release, CI/policy/ACL change, remote target operation or installed-app modification. Display name is **OpsPilot Captions**. README and repository metadata remain PA-owned and were not edited by this implementation.
