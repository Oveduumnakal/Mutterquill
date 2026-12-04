#!/bin/sh
# Build the speech engine (whisper.cpp plus Mutterquill's C layer) as shared libraries, ready to bundle (Linux).
# Usage: packaging/whispercpp/build.sh [output folder, default build/whispercpp-libs]
# Needs git, cmake, a C/C++ compiler and the Vulkan SDK (VULKAN_SDK set, glslc on PATH).
# The CPU part is built for every x86-64 processor level and picked at run time; Vulkan is used only if the
# computer has a Vulkan driver.
set -eu
here=$(dirname "$(readlink -f "$0")")
root=$(dirname "$(dirname "$here")")
. "$here/versions.env"
mkdir -p "${1:-$root/build/whispercpp-libs}"
out=$(readlink -f "${1:-$root/build/whispercpp-libs}")
source="$root/build/whisper.cpp-$WHISPER_COMMIT"
if [ ! -d "$source" ]; then
    git init -q "$source.part"
    git -C "$source.part" fetch -q --depth 1 https://github.com/ggml-org/whisper.cpp "$WHISPER_COMMIT"
    git -C "$source.part" checkout -q FETCH_HEAD
    mv "$source.part" "$source"
fi
build="$out.build"
cmake -S "$here" -B "$build" -DWHISPER_SOURCE="$source" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON \
    -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_VULKAN=ON \
    -DWHISPER_BUILD_EXAMPLES=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF \
    -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DCMAKE_INSTALL_RPATH='$ORIGIN'
cmake --build "$build" -j"$(nproc)"
rm -rf "$out"
mkdir -p "$out"
cp -P "$build"/bin/*.so* "$out"
rm -f "$out"/libparakeet.so*
ls -la "$out"
