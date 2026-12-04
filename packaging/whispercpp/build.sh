#!/bin/sh
# Build whisper.cpp as shared libraries plus Mutterquill's C layer, ready to bundle (Linux).
# Usage: packaging/whispercpp/build.sh <whisper.cpp source folder> <output folder>
# Needs cmake, a C/C++ compiler and the Vulkan SDK (glslc and headers).
# The CPU part is built for every x86-64 processor level and picked at run time; Vulkan loads only if present.
set -eu
source=$(readlink -f "$1")
mkdir -p "$2"
out=$(readlink -f "$2")
here=$(dirname "$(readlink -f "$0")")
build="$out.build"
cmake -S "$here" -B "$build" -DWHISPER_SOURCE="$source" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON \
    -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_VULKAN=ON \
    -DWHISPER_BUILD_EXAMPLES=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF \
    -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DCMAKE_INSTALL_RPATH='$ORIGIN'
cmake --build "$build" -j"$(nproc)"
rm -rf "$out"
mkdir -p "$out"
cp -P "$build"/bin/*.so* "$out"
ls -la "$out"
