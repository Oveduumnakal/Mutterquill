# whisper.cpp as shared libraries plus Mutterquill's C layer, all in <build>/bin (or bin/Release on Windows).
# Configure with -DWHISPER_SOURCE=<whisper.cpp source folder> and the options in build.sh.
cmake_minimum_required(VERSION 3.14)
project(mq_whisper C CXX)

set(WHISPER_SOURCE "" CACHE PATH "whisper.cpp source folder")
if(NOT WHISPER_SOURCE)
    message(FATAL_ERROR "set WHISPER_SOURCE to the whisper.cpp source folder")
endif()

set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
add_subdirectory(${WHISPER_SOURCE} whisper)

add_library(mq_whisper SHARED mq_whisper.c)
target_link_libraries(mq_whisper PRIVATE whisper ggml ggml-base)
set_target_properties(mq_whisper PROPERTIES C_VISIBILITY_PRESET hidden)
