/* Mutterquill's small C layer over whisper.cpp. Python calls these through ctypes, so it never has to mirror
 * whisper.cpp's parameter structs, which change between versions. */

#include <stddef.h>

#include "ggml-backend.h"
#include "whisper.h"

#if defined(_WIN32)
#define MQ_API __declspec(dllexport)
#else
#define MQ_API __attribute__((visibility("default")))
#endif

static void quiet(enum ggml_log_level level, const char * text, void * data) {
    (void) level;
    (void) text;
    (void) data;
}

/* Load the backends found in backend_dir (CPU variants, and Vulkan when the computer has it). */
MQ_API void mq_load_backends(const char * backend_dir, int verbose) {
    if (!verbose) {
        whisper_log_set(quiet, NULL);
    }
    ggml_backend_load_all_from_path(backend_dir);
}

/* Number of graphics devices whisper.cpp can use, and the name of one of them. */
MQ_API int mq_gpu_count(void) {
    int found = 0;
    for (size_t i = 0; i < ggml_backend_dev_count(); i++) {
        enum ggml_backend_dev_type type = ggml_backend_dev_type(ggml_backend_dev_get(i));
        found += type == GGML_BACKEND_DEVICE_TYPE_GPU || type == GGML_BACKEND_DEVICE_TYPE_IGPU;
    }
    return found;
}

static ggml_backend_dev_t graphics_device(int wanted) {
    int found = 0;
    for (size_t i = 0; i < ggml_backend_dev_count(); i++) {
        ggml_backend_dev_t device = ggml_backend_dev_get(i);
        enum ggml_backend_dev_type type = ggml_backend_dev_type(device);
        if (type == GGML_BACKEND_DEVICE_TYPE_GPU || type == GGML_BACKEND_DEVICE_TYPE_IGPU) {
            if (found++ == wanted) {
                return device;
            }
        }
    }
    return NULL;
}

MQ_API const char * mq_gpu_name(int wanted) {
    ggml_backend_dev_t device = graphics_device(wanted);
    return device ? ggml_backend_dev_description(device) : "";
}

/* 1 when the graphics device is built into the processor (shares its memory), 0 for a separate card. */
MQ_API int mq_gpu_integrated(int wanted) {
    ggml_backend_dev_t device = graphics_device(wanted);
    return device && ggml_backend_dev_type(device) == GGML_BACKEND_DEVICE_TYPE_IGPU;
}

MQ_API struct whisper_context * mq_open(const char * model_path, int use_gpu) {
    struct whisper_context_params params = whisper_context_default_params();
    params.use_gpu = use_gpu != 0;
    return whisper_init_from_file_with_params(model_path, params);
}

/* Greedy decoding with no carried-over context, as the app uses faster-whisper. Returns 0 on success. */
MQ_API int mq_run(struct whisper_context * context, const float * samples, int count, int threads) {
    struct whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.n_threads = threads;
    params.language = "en";
    params.no_context = true;
    params.greedy.best_of = 1;
    params.print_progress = false;
    params.print_realtime = false;
    params.print_timestamps = false;
    params.print_special = false;
    return whisper_full(context, params, samples, count);
}

MQ_API void mq_close(struct whisper_context * context) {
    whisper_free(context);
}
