# Single approved standard hosted-Windows attempt. No retries or environment repair.
$ErrorActionPreference = 'Stop'
$pin = 'd0802430b420b14c7cf197946dd0429c059eecfb'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_OS -ne 'Windows' -or
    $env:GITHUB_RUN_ATTEMPT -ne '1' -or
    $env:RUNNER_ARCH -ne 'X64' -or $env:GITHUB_REPOSITORY -ne 'mikepatraw/opspilot-captions' -or
    $env:GITHUB_REF -ne 'refs/heads/verify/windows-synthetic-d080243') { throw 'HOSTED_SCOPE_STOP' }
$app = Join-Path $env:GITHUB_WORKSPACE 'application'
$route = Join-Path $env:GITHUB_WORKSPACE 'route/verification/windows'
$build = Join-Path $env:RUNNER_TEMP 'opspilot-synthetic-build'
$evidence = Join-Path $env:RUNNER_TEMP 'opspilot-synthetic-evidence'
if ((Test-Path $build) -or (Test-Path $evidence)) { throw 'FRESH_PATH_STOP' }
New-Item -ItemType Directory $evidence | Out-Null
$actual = (& git -C $app rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $actual -ne $pin) { throw 'APPLICATION_PIN_STOP' }
Write-Output "APPLICATION_PIN=$actual WORKFLOW_SHA=$env:GITHUB_SHA"
Write-Output "RUNNER_IMAGE=$env:ImageOS $env:ImageVersion ARCH=$env:RUNNER_ARCH"
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = (& $vswhere -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
if ($LASTEXITCODE -ne 0 -or -not $vs) { throw 'VS2022_UNAVAILABLE' }
Import-Module "$vs\Common7\Tools\Microsoft.VisualStudio.DevShell.dll"
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64 -winsdk=10.0.26100.0'
Write-Output "SHELL_SDK=$env:WindowsSDKVersion TOOLSET=$env:VCToolsVersion"
if ($env:WindowsSDKVersion.TrimEnd('\') -ne '10.0.26100.0') { throw 'SHELL_SDK_STOP' }
cmake --version
if ($LASTEXITCODE -ne 0) { throw 'CMAKE_UNAVAILABLE' }
# CMake 3.27+ documented generator-platform version= pin; single quoted argument.
$configure = @('-S', $route, '-B', $build, '-G', 'Visual Studio 17 2022',
               '-A', 'x64,version=10.0.26100.0', '-T', 'v143', "-DPINNED_SOURCE:PATH=$app")
& cmake @configure
if ($LASTEXITCODE -ne 0) { throw 'CONFIGURE_FAILED' }
Get-Content "$build/resolved.txt"
[xml]$project = Get-Content "$build/production/call-captions-capture.vcxproj"
$versions = @($project.Project.PropertyGroup.WindowsTargetPlatformVersion | Where-Object { $_ })
if ($versions.Count -ne 1 -or $versions[0] -ne '10.0.26100.0') { throw 'PROJECT_RESOLVED_SDK_STOP' }
Write-Output "PROJECT_RESOLVED_SDK=$($versions[0])"
& cmake --build $build --config Release --verbose -- /verbosity:normal "/flp:logfile=$evidence/msbuild.log;verbosity=diagnostic"
if ($LASTEXITCODE -ne 0) { throw 'COMPILE_LINK_FAILED' }
Select-String -Path "$evidence/msbuild.log" -Pattern '^\s*(WindowsSdkDir|WindowsSDK_IncludePath|WindowsSDK_LibraryPath_x64|VCToolsInstallDir)\s*=' |
    ForEach-Object { $_.Line.Trim() } | Sort-Object -Unique | Write-Output
$helper = Join-Path $build 'production/Release/call-captions-capture.exe'
$fixture = Join-Path $build 'Release/synthetic-fixture.exe'
foreach ($file in @($helper,$fixture)) {
    $item = Get-Item $file
    $hash = (Get-FileHash $file -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Output "BINARY_IDENTITY name=$($item.Name) bytes=$($item.Length) sha256=$hash"
}
# FIRST runtime operation: read-only session/endpoint enumeration. No repair/fallback.
$preflight = & $fixture preflight
$preflightCode = $LASTEXITCODE
$preflight | Write-Output
$preflightPath = Join-Path $evidence 'preflight.json'
$preflight | Set-Content -Encoding utf8NoBOM $preflightPath
if ($preflightCode -ne 0 -or ($preflight | ConvertFrom-Json).status -ne 'PASS') {
    $blocked = '{"gate":"acceptance","status":"BLOCKED","reason":"HOSTED_AUDIO_SESSION_UNAVAILABLE","no_prestart_capture":"NOTRUN","A_selected":"NOTRUN","B_selected":"NOTRUN","captions":"NOTRUN","production_stop":"NOTRUN","late_fence":"NOTRUN","production_close":"NOTRUN","zero_orphans":"NOTRUN","capture_starts":0,"renderer_starts":0}'
    $blocked | Write-Output
    @('Native compile/link and resolved SDK: PASS', $preflight, $blocked,
      'No audio/session repair, retry, model installation, render or capture was attempted.') | Add-Content $env:GITHUB_STEP_SUMMARY
    exit 78
}
# Setup is conditional on actual native preflight PASS. Locked libraries, no global install.
python -m venv "$env:RUNNER_TEMP/opspilot-synthetic-venv"
if ($LASTEXITCODE -ne 0) { throw 'VENV_FAILED' }
$python = "$env:RUNNER_TEMP/opspilot-synthetic-venv/Scripts/python.exe"
& $python -m pip install --require-hashes -r "$app/requirements.lock"
if ($LASTEXITCODE -ne 0) { throw 'LOCKED_DEPENDENCIES_FAILED' }
& $python "$route/prepare_model.py" "$env:RUNNER_TEMP/opspilot-synthetic-model"
if ($LASTEXITCODE -ne 0) { throw 'MODEL_BINDING_FAILED' }
$env:PYTHONPATH = "$app/src"
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python "$route/acceptance.py" $helper $fixture "$env:RUNNER_TEMP/opspilot-synthetic-model/vosk-model-small-en-us-0.15" $preflightPath
$result = $LASTEXITCODE
if ($result -ne 0) { throw 'SYNTHETIC_ACCEPTANCE_FAILED_NO_RETRY' }
