// Inert host fixture only: no Windows headers, devices, audio or processes.
// The runner inserts unchanged production admission/activation statements below.
#include "policy.hpp"
#include <cstdint>
#include <cstdio>
#include <cwchar>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

using DWORD = std::uint32_t;
using BYTE = unsigned char;
using HRESULT = long;
constexpr HRESULT E_INVALIDARG = -1, E_ACCESSDENIED = -2, E_OUTOFMEMORY = -3;
constexpr DWORD MAXDWORD = 0xffffffffu;
constexpr DWORD PROCESS_QUERY_LIMITED_INFORMATION = 1, SYNCHRONIZE = 2;
constexpr DWORD WAIT_TIMEOUT = 258;
constexpr bool FALSE = false;
#define FAILED(hr) ((hr) < 0)
#define __uuidof(type) 42

struct Process { DWORD pid; std::uint64_t birth; bool alive = true; };
using HANDLE = Process*;
const HANDLE INVALID_HANDLE_VALUE = nullptr;
struct FILETIME { DWORD dwLowDateTime = 0, dwHighDateTime = 0; };
Process selected{101, 1001}, worker{202, 2002}, helper{303, 3003};
static HANDLE OpenProcess(DWORD, bool, DWORD pid) {
    for (auto* process : {&selected, &worker, &helper})
        if (process->pid == pid) return process;
    return nullptr;
}
static bool CloseHandle(HANDLE) { return true; }
static bool GetProcessTimes(HANDLE process, FILETIME* birth, FILETIME*, FILETIME*, FILETIME*) {
    birth->dwLowDateTime = static_cast<DWORD>(process->birth);
    birth->dwHighDateTime = static_cast<DWORD>(process->birth >> 32);
    return true;
}
static DWORD GetCurrentProcessId() { return helper.pid; }
static DWORD WaitForSingleObject(HANDLE process, DWORD) {
    return process->alive ? WAIT_TIMEOUT : 0;
}

// Model the SDK fields at the call boundary; this is not SDK/ABI qualification.
constexpr int AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK = 1;
constexpr int PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE = 0;
constexpr int PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE = 1;
constexpr int VT_BLOB = 65;
constexpr auto VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK = L"inert-process-loopback";
struct AUDIOCLIENT_ACTIVATION_PARAMS {
    int ActivationType = 0;
    struct { DWORD TargetProcessId = 0; int ProcessLoopbackMode = -1; } ProcessLoopbackParams;
};
struct PROPVARIANT {
    int vt = 0;
    struct { std::size_t cbSize = 0; BYTE* pBlobData = nullptr; } blob;
};
struct IActivateAudioInterfaceAsyncOperation {};
template<class T> struct ComPtr { T* value = nullptr; T** operator&() { return &value; } };
struct Completion {
    struct { bool value = true; } ready;
    Completion* Get() { return this; }
    explicit operator bool() const { return true; }
    Completion* operator->() { return this; }
};
namespace Microsoft::WRL {
    template<class T> T Make() { return T{}; }
}
struct Activation {
    std::wstring device;
    int iid, type, mode, variant_type;
    DWORD pid;
    std::size_t size;
};
std::vector<Activation> activations;
static HRESULT ActivateAudioInterfaceAsync(const wchar_t* device, int iid, PROPVARIANT* variant,
                                           Completion*, IActivateAudioInterfaceAsyncOperation**) {
    if (!variant->blob.pBlobData) throw std::runtime_error("missing activation blob");
    const auto& request = *reinterpret_cast<AUDIOCLIENT_ACTIVATION_PARAMS*>(variant->blob.pBlobData);
    activations.push_back({device, iid, request.ActivationType,
        request.ProcessLoopbackParams.ProcessLoopbackMode, variant->vt,
        request.ProcessLoopbackParams.TargetProcessId, variant->blob.cbSize});
    return 0;
}

// INSERT_PRODUCTION_SOURCE

static void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
static void run(const wchar_t* pid, const wchar_t* birth, const wchar_t* owner,
                const wchar_t* owner_birth, bool admitted) {
    activations.clear();
    const wchar_t* values[] = {L"inert-helper", pid, birth, owner, owner_birth};
    wchar_t* argv[5];
    for (int i = 0; i != 5; ++i) argv[i] = const_cast<wchar_t*>(values[i]);
    bool accepted = false;
    try { accepted = capture(5, argv) == 0; }
    catch (HRESULT) { /* Production admission rejection only. */ }
    require(admitted || activations.empty(), "rejected source reached activation");
    require(accepted == admitted, "admission result mismatch");
    if (!admitted) return;
    require(activations.size() == 1, "expected exactly one activation");
    const auto& activation = activations.front();
    require(activation.pid == selected.pid, "selected PID did not reach activation (worker/helper selected)");
    require(activation.mode == PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE,
            "activation mode was not include-only");
    require(activation.type == AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
            "wrong activation type");
    require(activation.device == VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, "wrong activation device");
    require(activation.variant_type == VT_BLOB && activation.size == sizeof(AUDIOCLIENT_ACTIVATION_PARAMS),
            "wrong activation blob");
    require(activation.iid == 42, "wrong interface");
}
int main() {
    try {
        // Selected A versus unselected B (the recognition worker) and helper C.
        run(L"101", L"1001", L"202", L"2002", true);
        run(L"101", L"9999", L"202", L"2002", false); // stale selected identity
        run(L"202", L"1001", L"202", L"2002", false); // B is not selected A
        run(L"303", L"3003", L"202", L"2002", false); // helper itself
        run(L"101", L"0", L"202", L"2002", false);
        run(L"0", L"1001", L"202", L"2002", false);
        run(L"404", L"1001", L"202", L"2002", false); // unavailable
        run(L"101", L"1001", L"202", L"9999", false); // owner PID reuse
        selected.alive = false;
        run(L"101", L"1001", L"202", L"2002", false);
        selected.alive = true;
        worker.alive = false;
        run(L"101", L"1001", L"202", L"2002", false);
        std::puts("PASS: production selected-PID/include-only activation; 9 rejected sources made zero calls (inert, not WASAPI proof)");
        return 0;
    } catch (const std::exception& error) {
        std::printf("FAIL: %s\n", error.what());
        return 1;
    }
}
