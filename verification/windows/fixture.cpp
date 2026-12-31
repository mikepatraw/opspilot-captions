// Test-only, no capture APIs. Read-only preflight OR owned synthetic renderer.
#include <windows.h>
#include <mmdeviceapi.h>
#include <mmsystem.h>
#include <sapi.h>
#include <wtsapi32.h>
#include <wrl/client.h>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <string>
#include <thread>
#include <vector>
using Microsoft::WRL::ComPtr;

static int preflight() {
    DWORD session = 0;
    const bool sessionKnown = ProcessIdToSessionId(GetCurrentProcessId(), &session) != FALSE;
    LPWSTR stateRaw = nullptr;
    DWORD bytes = 0;
    bool active = false;
    if (sessionKnown && WTSQuerySessionInformationW(WTS_CURRENT_SERVER_HANDLE, session,
            WTSConnectState, &stateRaw, &bytes)) {
        if (bytes >= sizeof(WTS_CONNECTSTATE_CLASS))
            active = *reinterpret_cast<WTS_CONNECTSTATE_CLASS*>(stateRaw) == WTSActive;
        WTSFreeMemory(stateRaw);
    }
    USEROBJECTFLAGS flags{};
    DWORD needed = 0;
    const bool visible = GetUserObjectInformationW(GetProcessWindowStation(), UOI_FLAGS,
        &flags, sizeof(flags), &needed) && (flags.dwFlags & WSF_VISIBLE);
    HDESK desktop = OpenInputDesktop(0, FALSE, DESKTOP_READOBJECTS);
    const bool inputDesktop = desktop != nullptr;
    if (desktop) CloseDesktop(desktop);
    ComPtr<IMMDeviceEnumerator> enumerator;
    ComPtr<IMMDeviceCollection> devices;
    ComPtr<IMMDevice> endpoint;
    UINT count = 0;
    HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                 IID_PPV_ARGS(&enumerator));
    if (SUCCEEDED(hr)) hr = enumerator->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &devices);
    if (SUCCEEDED(hr)) hr = devices->GetCount(&count);
    HRESULT defaultHr = E_FAIL;
    if (enumerator) defaultHr = enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &endpoint);
    const bool usable = sessionKnown && session != 0 && active && visible && inputDesktop &&
                        SUCCEEDED(hr) && count > 0 && SUCCEEDED(defaultHr);
    std::printf("{\"gate\":\"preflight\",\"status\":\"%s\",\"session_id\":%lu,"
        "\"session_known\":%s,\"wts_active\":%s,\"visible_station\":%s,"
        "\"input_desktop\":%s,\"active_render_count\":%u,\"enumeration_hr\":\"0x%08lX\","
        "\"default_render_hr\":\"0x%08lX\",\"capture_starts\":0,\"renderer_starts\":0}\n",
        usable ? "PASS" : "BLOCKED", session, sessionKnown ? "true" : "false",
        active ? "true" : "false", visible ? "true" : "false", inputDesktop ? "true" : "false",
        count, static_cast<unsigned long>(hr), static_cast<unsigned long>(defaultHr));
    return usable ? 0 : 78;
}

static int render(bool a) {
    // Visible, owned tree root. No external shared speech broker/player is launched.
    HWND window = CreateWindowExW(0, L"STATIC", a ? L"Synthetic A" : L"Synthetic B",
        WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 240, 100, nullptr, nullptr, nullptr, nullptr);
    if (!window) return 2;
    ComPtr<ISpVoice> voice;
    if (FAILED(CoCreateInstance(CLSID_SpVoice, nullptr, CLSCTX_INPROC_SERVER,
                                IID_PPV_ARGS(&voice)))) return 3;
    WAVEFORMATEX format{};
    format.wFormatTag = WAVE_FORMAT_PCM;
    format.nChannels = 2;
    format.nSamplesPerSec = 44100;
    format.wBitsPerSample = 16;
    format.nBlockAlign = 4;
    format.nAvgBytesPerSec = 176400;
    HWAVEOUT output = nullptr;
    if (waveOutOpen(&output, WAVE_MAPPER, &format, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR) return 4;
    std::atomic<bool> running{true}, tone{false}, failed{false};
    std::thread playback([&]() {
        std::vector<short> pcm(4410 * 2);
        unsigned long long sample = 0;
        while (running && !failed) {
            for (size_t i = 0; i < pcm.size(); i += 2, ++sample) {
                const short value = tone ? static_cast<short>(6000 * std::sin(
                    6.283185307179586 * (a ? 997.0 : 1511.0) * static_cast<double>(sample) / 44100)) : 0;
                pcm[i] = pcm[i + 1] = value;
            }
            WAVEHDR header{};
            header.lpData = reinterpret_cast<LPSTR>(pcm.data());
            header.dwBufferLength = static_cast<DWORD>(pcm.size() * sizeof(short));
            if (waveOutPrepareHeader(output, &header, sizeof(header)) != MMSYSERR_NOERROR) { failed = true; break; }
            if (waveOutWrite(output, &header, sizeof(header)) != MMSYSERR_NOERROR) { failed = true; }
            while (!failed && !(header.dwFlags & WHDR_DONE)) Sleep(2);
            if (waveOutUnprepareHeader(output, &header, sizeof(header)) != MMSYSERR_NOERROR) failed = true;
        }
    });
    std::cout << "ready\n" << std::flush;
    std::string command;
    int code = 0;
    while (std::getline(std::cin, command)) {
        if (command == "on") tone = true;
        else if (command == "off") tone = false;
        else if (command == "say") {
            const HRESULT result = voice->Speak(a ? L"alpha seven. alpha seven. alpha seven." :
                L"bravo nine. bravo nine. bravo nine.", SPF_DEFAULT, nullptr);
            if (FAILED(result)) { code = 5; break; }
        } else if (command == "quit") break;
        else { code = 6; break; }
        if (failed) { code = 7; break; }
        std::cout << "ok\n" << std::flush;
    }
    running = false;
    playback.join();
    waveOutClose(output);
    DestroyWindow(window);
    return failed ? 7 : code;
}
int main(int argc, char** argv) {
    if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) return 2;
    int result = 2;
    if (argc == 2 && std::string(argv[1]) == "preflight") result = preflight();
    else if (argc == 3 && std::string(argv[1]) == "render" &&
             (std::string(argv[2]) == "A" || std::string(argv[2]) == "B")) result = render(std::string(argv[2]) == "A");
    CoUninitialize();
    return result;
}
