// Fresh implementation from documented Microsoft WASAPI interfaces; no file capture.
#include <windows.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <mmdeviceapi.h>
#include <wrl.h>
#include <wrl/implements.h>
#include <cstdint>
#include <cstdio>
#include <cwchar>
#include <limits>
#include <vector>
#include "policy.hpp"

using Microsoft::WRL::ComPtr;
using Microsoft::WRL::FtmBase;
using Microsoft::WRL::RuntimeClass;
using Microsoft::WRL::RuntimeClassFlags;
using Microsoft::WRL::ClassicCom;

struct Handle {
    HANDLE value = nullptr;
    explicit Handle(HANDLE h = nullptr) : value(h) {}
    ~Handle() { if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value); }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
};

static void check(HRESULT hr, const char* stage) {
    if (FAILED(hr)) {
        std::fprintf(stderr, "%s 0x%08lX\n", stage, static_cast<unsigned long>(hr));
        throw hr;
    }
}

class Completion final : public RuntimeClass<RuntimeClassFlags<ClassicCom>,
    FtmBase, IActivateAudioInterfaceCompletionHandler> {
public:
    Handle ready{CreateEventW(nullptr, TRUE, FALSE, nullptr)};
    HRESULT result = E_PENDING;
    ComPtr<IAudioClient> client;
    STDMETHOD(ActivateCompleted)(IActivateAudioInterfaceAsyncOperation* operation) override {
        HRESULT activation = E_FAIL;
        ComPtr<IUnknown> unknown;
        result = operation->GetActivateResult(&activation, &unknown);
        if (SUCCEEDED(result)) result = activation;
        if (SUCCEEDED(result)) result = unknown.As(&client);
        SetEvent(ready.value);
        return S_OK;
    }
};

static std::uint64_t number(const wchar_t* text) {
    if (!text || !*text) throw E_INVALIDARG;
    std::uint64_t value = 0;
    for (const wchar_t* p = text; *p; ++p) {
        if (*p < L'0' || *p > L'9') throw E_INVALIDARG;
        auto digit = static_cast<std::uint64_t>(*p - L'0');
        if (value > (std::numeric_limits<std::uint64_t>::max() - digit) / 10) throw E_INVALIDARG;
        value = value * 10 + digit;
    }
    return value;
}

static std::uint64_t created(HANDLE process) {
    FILETIME birth{}, exit{}, kernel{}, user{};
    if (!GetProcessTimes(process, &birth, &exit, &kernel, &user)) throw E_ACCESSDENIED;
    return (static_cast<std::uint64_t>(birth.dwHighDateTime) << 32) | birth.dwLowDateTime;
}

static bool write_bytes(const void* data, DWORD size) {
    const auto* cursor = static_cast<const BYTE*>(data);
    while (size) {
        DWORD written = 0;
        if (!WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), cursor, size, &written, nullptr) || !written)
            return false;
        size -= written;
        cursor += written;
    }
    return true;
}

static int capture(int argc, wchar_t** argv) {
    if (argc != 5) throw E_INVALIDARG;
    const auto pid64 = number(argv[1]);
    const auto parent64 = number(argv[3]);
    if (!pid64 || pid64 > MAXDWORD || !parent64 || parent64 > MAXDWORD || pid64 == parent64)
        throw E_INVALIDARG;
    const auto pid = static_cast<DWORD>(pid64);
    Handle target{OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, pid)};
    Handle parent{OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE,
                              static_cast<DWORD>(parent64))};
    if (!target.value || !parent.value) throw E_ACCESSDENIED;
    if (!captions::same_source({pid, number(argv[2])}, {pid, created(target.value)}, GetCurrentProcessId()) ||
        created(parent.value) != number(argv[4]) ||
        WaitForSingleObject(target.value, 0) != WAIT_TIMEOUT ||
        WaitForSingleObject(parent.value, 0) != WAIT_TIMEOUT) throw E_INVALIDARG;

    AUDIOCLIENT_ACTIVATION_PARAMS parameters{};
    parameters.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
    parameters.ProcessLoopbackParams.TargetProcessId = pid;
    parameters.ProcessLoopbackParams.ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;
    static_assert(PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE == captions::include_tree_mode);
    PROPVARIANT variant{};
    variant.vt = VT_BLOB;
    variant.blob.cbSize = sizeof(parameters);
    variant.blob.pBlobData = reinterpret_cast<BYTE*>(&parameters);
    auto completion = Microsoft::WRL::Make<Completion>();
    if (!completion || !completion->ready.value) throw E_OUTOFMEMORY;
    ComPtr<IActivateAudioInterfaceAsyncOperation> operation;
    check(ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, __uuidof(IAudioClient),
              &variant, completion.Get(), &operation), "activate-call");
    HANDLE activationWaits[] = {completion->ready.value, parent.value, target.value};
    const auto admission = WaitForMultipleObjects(3, activationWaits, FALSE, 10000);
    if (admission != WAIT_OBJECT_0) {
        // Activation has no cancellation API. Exit the dedicated helper; never free a live callback.
        std::fprintf(stderr, "activation-timeout-or-owner-exit\n");
        ExitProcess(3);
    }
    check(completion->result, "activate-result");
    auto client = completion->client;
    operation.Reset();
    // Known Microsoft process-loopback sample format. Vosk gets a mono downmix at 44100 Hz.
    WAVEFORMATEX format{};
    format.wFormatTag = WAVE_FORMAT_PCM;
    format.nChannels = 2;
    format.nSamplesPerSec = 44100;
    format.wBitsPerSample = 16;
    format.nBlockAlign = 4;
    format.nAvgBytesPerSec = 176400;
    check(client->Initialize(AUDCLNT_SHAREMODE_SHARED,
          AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,
          0, 0, &format, nullptr), "initialize");
    Handle audioEvent{CreateEventW(nullptr, FALSE, FALSE, nullptr)};
    if (!audioEvent.value) throw E_OUTOFMEMORY;
    check(client->SetEventHandle(audioEvent.value), "event");
    ComPtr<IAudioCaptureClient> reader;
    check(client->GetService(IID_PPV_ARGS(&reader)), "capture-service");
    check(client->Start(), "start");
    // Error paths below still stop and release on this same capture-owner MTA thread.
    struct Stop { IAudioClient* p; ~Stop() { p->Stop(); } } stop{client.Get()};
    if (!write_bytes("CCPCM01\n", 8)) return 4;
    HANDLE waits[] = {parent.value, target.value, audioEvent.value};
    for (;;) {
        DWORD wait = WaitForMultipleObjects(3, waits, FALSE, 250);
        if (wait == WAIT_OBJECT_0) return 0;
        if (wait == WAIT_OBJECT_0 + 1) return 5;
        if (wait == WAIT_TIMEOUT) continue;
        if (wait != WAIT_OBJECT_0 + 2) throw E_FAIL;
        UINT32 packet = 0;
        check(reader->GetNextPacketSize(&packet), "packet-size");
        while (packet) {
            if (WaitForSingleObject(parent.value, 0) != WAIT_TIMEOUT) return 0;
            if (WaitForSingleObject(target.value, 0) != WAIT_TIMEOUT) return 5;
            BYTE* bytes = nullptr;
            UINT32 frames = 0;
            DWORD flags = 0;
            check(reader->GetBuffer(&bytes, &frames, &flags, nullptr, nullptr), "get-buffer");
            struct PacketLease {
                IAudioCaptureClient* capture;
                UINT32 count;
                bool returned = false;
                ~PacketLease() { if (!returned) capture->ReleaseBuffer(count); }
            } lease{reader.Get(), frames};
            // Return the WASAPI packet before blocking on the pipe, including exception paths.
            if (frames > 44100) throw E_FAIL;
            const DWORD size = frames * 4;
            std::vector<BYTE> copy(size, 0);
            if (!(flags & AUDCLNT_BUFFERFLAGS_SILENT) && size) {
                if (!bytes) throw E_POINTER;
                CopyMemory(copy.data(), bytes, size);
            }
            const HRESULT released = reader->ReleaseBuffer(frames);
            lease.returned = true;
            check(released, "release-buffer");
            // A discontinuity means missing source audio. Stop rather than invent continuity.
            if (flags & AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY) {
                std::fprintf(stderr, "audio-discontinuity\n");
                return 6;
            }
            if (!write_bytes(copy.data(), size)) return 4;
            check(reader->GetNextPacketSize(&packet), "packet-size");
        }
    }
}

int wmain(int argc, wchar_t** argv) {
    const HRESULT init = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    if (FAILED(init)) return 2;
    int result = 2;
    try { result = capture(argc, argv); }
    catch (HRESULT hr) { std::fprintf(stderr, "capture-failed 0x%08lX\n", static_cast<unsigned long>(hr)); }
    catch (...) { std::fprintf(stderr, "capture-failed\n"); }
    CoUninitialize();
    return result;
}
