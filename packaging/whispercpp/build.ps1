# Build the speech engine (whisper.cpp plus Mutterquill's C layer) as DLLs, ready to bundle (Windows).
# Usage: powershell -File packaging\whispercpp\build.ps1 [output folder, default build\whispercpp-libs]
# Needs git, cmake, Visual Studio's C++ tools and the Vulkan SDK (VULKAN_SDK set).
param([string]$Out = "")
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Split-Path (Split-Path $here)
$pins = @{}
Get-Content "$here\versions.env" | Where-Object { $_ -match "^\w+=" } | ForEach-Object {
    $name, $value = $_ -split "=", 2
    $pins[$name] = $value
}
if (-not $Out) { $Out = "$root\build\whispercpp-libs" }
$source = "$root\build\whisper.cpp-$($pins.WHISPER_COMMIT)"
if (-not (Test-Path $source)) {
    git init -q "$source.part"
    git -C "$source.part" fetch -q --depth 1 https://github.com/ggml-org/whisper.cpp $pins.WHISPER_COMMIT
    git -C "$source.part" checkout -q FETCH_HEAD
    if ($LASTEXITCODE -ne 0) { throw "could not fetch whisper.cpp" }
    Move-Item "$source.part" $source
}
$build = "$Out.build"
cmake -S $here -B $build "-DWHISPER_SOURCE=$source" -DBUILD_SHARED_LIBS=ON `
    -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_VULKAN=ON `
    -DWHISPER_BUILD_EXAMPLES=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF
if ($LASTEXITCODE -ne 0) { throw "configure failed" }
cmake --build $build --config Release -j 4
if ($LASTEXITCODE -ne 0) { throw "build failed" }
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $Out
New-Item -ItemType Directory -Force $Out | Out-Null
Get-ChildItem -Recurse "$build\bin" -Filter *.dll | Where-Object Name -notlike "parakeet*" |
    Copy-Item -Destination $Out
Get-ChildItem $Out | Format-Table Name, Length -AutoSize
